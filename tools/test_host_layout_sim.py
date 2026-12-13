"""Host-side harness for the real ZMK driver with mocked Zephyr I/O."""
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
STUB = r"""
#include <assert.h>
#include <stddef.h>
#include <sys/types.h>
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
#define CONFIG_SETTINGS 1
#define CONFIG_ZMK_BEHAVIOR_METADATA 0
#define CONFIG_ZMK_LOG_LEVEL 0
#define IS_ENABLED(x) (x)
#define ZMK_KEYMAP_LEN 77
#define CONFIG_BT_MAX_PAIRED 11
#define CONFIG_ZMK_SPLIT_BLE_CENTRAL_PERIPHERALS 1
#define LOG_MODULE_REGISTER(...)
#define LOG_ERR(...)
#define BUILD_ASSERT(x, msg) _Static_assert(x,msg)
#define K_MUTEX_DEFINE(x) int x
#define K_FOREVER 0
#define zmk_behavior_get_empty_param_metadata NULL
#define DT_INST_FOREACH_STATUS_OKAY(x)
#define SETTINGS_STATIC_HANDLER_DEFINE(...)
#define ZMK_BEHAVIOR_OPAQUE 0
#define BEHAVIOR_LOCALITY_CENTRAL 0

struct zmk_behavior_binding {const char *behavior_dev; uint32_t param1,param2;};
struct zmk_behavior_binding_event {uint32_t position;};
struct device {const void *config; void *data;};
struct behavior_driver_api {
 int locality;
 int (*binding_pressed)(struct zmk_behavior_binding *, struct zmk_behavior_binding_event);
 int (*binding_released)(struct zmk_behavior_binding *, struct zmk_behavior_binding_event);
};
enum zmk_transport { ZMK_TRANSPORT_USB, ZMK_TRANSPORT_BLE };
struct zmk_endpoint_instance {enum zmk_transport transport; struct { int profile_index; } ble;};
static struct zmk_endpoint_instance selected;
static struct zmk_endpoint_instance zmk_endpoints_selected(void) {return selected;}
static struct device routed_dev, key_dev;
static const struct device *zmk_behavior_get_binding(const char *name) {
 return strcmp(name,"route")==0 ? &routed_dev : &key_dev;
}
static bool device_is_ready(const struct device *d) {return d!=NULL;}
static uint32_t recent_code, recent_layer;
static bool recent_press;
static int zmk_behavior_invoke_binding(struct zmk_behavior_binding *b,
 struct zmk_behavior_binding_event event, bool p) {
 assert(event.position==32); recent_code=b->param2; recent_layer=b->param1; recent_press=p; return 0;
}
"""
CASES = r"""
int main(void) {
 bool jis=false;
 selected.transport=ZMK_TRANSPORT_USB;
 assert(zaruball_get_selected_mode(&jis)==0 && jis);
 selected.transport=ZMK_TRANSPORT_BLE;
 for (int idx=0; idx<10; idx++) {
   selected.ble.profile_index=idx;
   assert(zaruball_get_selected_mode(&jis)==0 && jis==(idx<5));
 }
 selected.ble.profile_index=10;
 assert(zaruball_get_selected_mode(&jis)==-ERANGE);
 selected.ble.profile_index=4;
 struct zaruball_route_config conf={.bindings={{"lt",3,0x31},{"lt",3,0x89}}};
 struct zaruball_route_data data={0};
 routed_dev=(struct device){.config=&conf,.data=&data};
 struct zmk_behavior_binding route={.behavior_dev="route"};
 struct zmk_behavior_binding_event event={.position=32};
 assert(zaruball_route_pressed(&route,event)==0);
 assert(recent_press && recent_code==0x89 && recent_layer==3);
 assert(zaruball_route_pressed(&route,event)<0);
 selected.ble.profile_index=5;
 assert(zaruball_route_released(&route,event)==0);
 assert(!recent_press && recent_code==0x89 && recent_layer==3);
 assert(zaruball_route_pressed(&route,event)==0 && recent_code==0x31);
 assert(zaruball_route_released(&route,event)==0 && recent_code==0x31);
 selected.ble.profile_index=31;
 assert(zaruball_get_selected_mode(&jis)<0);
 return 0;
}
"""

import shutil
import unittest

class ProfileRouting(unittest.TestCase):
    @unittest.skipUnless(shutil.which("cc"), "host C compiler unavailable")
    def test_profile_boundaries_and_release(self):
        driver = (ROOT / "src/host_layout.c").read_text(encoding="utf-8")
        driver = re.sub(r"(?m)^#include <(?:zephyr/|zmk/|drivers/)[^>]+>\n", "", driver)
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)
            (path / "harness.c").write_text(STUB + driver + CASES, encoding="utf-8")
            subprocess.run(["cc", "-std=c11", str(path / "harness.c"),
                            "-o", str(path / "harness")], check=True)
            subprocess.run([str(path / "harness")], check=True)
