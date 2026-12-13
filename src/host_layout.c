/*
 * SPDX-License-Identifier: MIT
 *
 * ZMK 0.3 central host-layout behaviors.
 *
 * Required devicetree bindings:
 *
 *   zaruball,behavior-host-route:
 *     #binding-cells: 0
 *     bindings: phandle-array, required, exactly two entries: US, then JIS
 * USB and BLE 1–5 use the JIS route; BLE 6–10 use the unchanged US route.
 * The binding chosen on press is retained until release. No settings writes.
 *
 */

#include <errno.h>
#include <stdbool.h>
#include <stdint.h>

#include <zephyr/device.h>
#include <zephyr/devicetree.h>
#include <zephyr/logging/log.h>
#include <zephyr/sys/util.h>

#include <drivers/behavior.h>
#include <zmk/behavior.h>
#include <zmk/endpoints.h>
#include <zmk/keymap.h>
#include <zmk/matrix.h>

LOG_MODULE_REGISTER(zaruball_host_layout, CONFIG_ZMK_LOG_LEVEL);

static bool zaruball_position_valid(struct zmk_behavior_binding_event event) {
    /* The cast also rejects a negative position if its underlying type is signed. */
    return (uint32_t)event.position < (uint32_t)ZMK_KEYMAP_LEN;
}

enum {
    ZARUBALL_WINDOWS_PROFILE_COUNT = 5,
    ZARUBALL_BLE_PROFILE_COUNT = 10,
};

BUILD_ASSERT(ZMK_KEYMAP_LEN > 0, "A nonempty keymap is required");
BUILD_ASSERT(CONFIG_BT_MAX_PAIRED - CONFIG_ZMK_SPLIT_BLE_CENTRAL_PERIPHERALS ==
                 ZARUBALL_BLE_PROFILE_COUNT,
             "This layout policy requires ten host profiles");

static int zaruball_get_selected_mode(bool *jis) {
    const struct zmk_endpoint_instance endpoint = zmk_endpoints_selected();
    switch (endpoint.transport) {
    case ZMK_TRANSPORT_USB:
        *jis = true;
        return 0;
    case ZMK_TRANSPORT_BLE: {
        const unsigned int profile_index = endpoint.ble.profile_index;
        if (profile_index >= ZARUBALL_BLE_PROFILE_COUNT) {
            return -ERANGE;
        }
        *jis = profile_index < ZARUBALL_WINDOWS_PROFILE_COUNT;
        return 0;
    }
    default:
        return -ENOTSUP;
    }
}

/* ------------------------------------------------------------------------- */
/* Host route: bindings[0] = US, bindings[1] = JIS.                            */
/* ------------------------------------------------------------------------- */

struct zaruball_route_config {
    struct zmk_behavior_binding bindings[2];
};

enum zaruball_route_state {
    ZARUBALL_ROUTE_IDLE,
    ZARUBALL_ROUTE_PRESSING,
    ZARUBALL_ROUTE_HELD,
    ZARUBALL_ROUTE_RELEASING,
};

struct zaruball_route_press {
    enum zaruball_route_state state;
    struct zmk_behavior_binding child;
};

struct zaruball_route_data {
    struct zaruball_route_press positions[ZMK_KEYMAP_LEN];
};

static int zaruball_route_pressed(struct zmk_behavior_binding *binding,
                                   struct zmk_behavior_binding_event event) {
    if (!zaruball_position_valid(event)) {
        LOG_ERR("Host-route position is outside the keymap");
        return -EINVAL;
    }

    const struct device *dev = zmk_behavior_get_binding(binding->behavior_dev);
    if (dev == NULL || !device_is_ready(dev)) {
        LOG_ERR("Host-route device is unavailable");
        return -ENODEV;
    }

    const struct zaruball_route_config *cfg = dev->config;
    struct zaruball_route_data *data = dev->data;
    struct zaruball_route_press *press = &data->positions[event.position];

    if (press->state != ZARUBALL_ROUTE_IDLE) {
        LOG_ERR("Duplicate or recursive host-route press");
        return -EBUSY;
    }

    bool jis;
    int err = zaruball_get_selected_mode(&jis);
    if (err < 0) {
        return err;
    }

    /*
     * Copy both parameters and the device name. Never select again at release,
     * even if the selected endpoint or its layout changes while held.
     */
    press->child = cfg->bindings[jis ? 1 : 0];

    const struct device *child = zmk_behavior_get_binding(press->child.behavior_dev);
    if (child == NULL || !device_is_ready(child)) {
        LOG_ERR("Host-route child device is unavailable");
        return -ENODEV;
    }

    press->state = ZARUBALL_ROUTE_PRESSING;
    err = zmk_behavior_invoke_binding(&press->child, event, true);

    if (err < 0) {
        press->state = ZARUBALL_ROUTE_IDLE;
        LOG_ERR("Host-route child press failed (%d)", err);
        return err;
    }

    press->state = ZARUBALL_ROUTE_HELD;
    return err;
}

static int zaruball_route_released(struct zmk_behavior_binding *binding,
                                    struct zmk_behavior_binding_event event) {
    if (!zaruball_position_valid(event)) {
        LOG_ERR("Host-route position is outside the keymap");
        return -EINVAL;
    }

    const struct device *dev = zmk_behavior_get_binding(binding->behavior_dev);
    if (dev == NULL || !device_is_ready(dev)) {
        LOG_ERR("Host-route device is unavailable");
        return -ENODEV;
    }

    struct zaruball_route_data *data = dev->data;
    struct zaruball_route_press *press = &data->positions[event.position];

    if (press->state != ZARUBALL_ROUTE_HELD) {
        LOG_ERR("Unmatched or recursive host-route release");
        return press->state == ZARUBALL_ROUTE_IDLE ? -EINVAL : -EBUSY;
    }

    press->state = ZARUBALL_ROUTE_RELEASING;
    int err = zmk_behavior_invoke_binding(&press->child, event, false);

    /*
     * Consume this release even on failure. A child may have applied side
     * effects before returning an error; automatically retrying is unsafe.
     */
    press->state = ZARUBALL_ROUTE_IDLE;

    if (err < 0) {
        LOG_ERR("Host-route child release failed (%d)", err);
    }

    return err;
}

static const struct behavior_driver_api zaruball_route_api = {
    .locality = BEHAVIOR_LOCALITY_CENTRAL,
    .binding_pressed = zaruball_route_pressed,
    .binding_released = zaruball_route_released,
#if IS_ENABLED(CONFIG_ZMK_BEHAVIOR_METADATA)
    .get_parameter_metadata = zmk_behavior_get_empty_param_metadata,
#endif
};

#define DT_DRV_COMPAT zaruball_behavior_host_route

#define ZARUBALL_ROUTE_CHILD(inst, idx)                                              \
    {                                                                               \
        .behavior_dev = DEVICE_DT_NAME(DT_INST_PHANDLE_BY_IDX(inst, bindings, idx)),  \
        .param1 = COND_CODE_1(                                                       \
            DT_INST_PHA_HAS_CELL_AT_IDX(inst, bindings, idx, param1),                 \
            (DT_INST_PHA_BY_IDX(inst, bindings, idx, param1)), (0)),                  \
        .param2 = COND_CODE_1(                                                       \
            DT_INST_PHA_HAS_CELL_AT_IDX(inst, bindings, idx, param2),                 \
            (DT_INST_PHA_BY_IDX(inst, bindings, idx, param2)), (0)),                  \
    }

#define ZARUBALL_ROUTE_DEFINE(inst)                                                  \
    BUILD_ASSERT(DT_INST_PROP_LEN(inst, bindings) == 2,                               \
                 "host-route requires exactly two bindings: US, then JIS");          \
    static const struct zaruball_route_config zaruball_route_config_##inst = {       \
        .bindings = {                                                               \
            ZARUBALL_ROUTE_CHILD(inst, 0),                                           \
            ZARUBALL_ROUTE_CHILD(inst, 1),                                           \
        },                                                                          \
    };                                                                              \
    static struct zaruball_route_data zaruball_route_data_##inst;                    \
    BEHAVIOR_DT_INST_DEFINE(inst, NULL, NULL, &zaruball_route_data_##inst,             \
                            &zaruball_route_config_##inst, POST_KERNEL,              \
                            CONFIG_KERNEL_INIT_PRIORITY_DEFAULT,                    \
                            &zaruball_route_api);

DT_INST_FOREACH_STATUS_OKAY(ZARUBALL_ROUTE_DEFINE)

#undef ZARUBALL_ROUTE_DEFINE
#undef ZARUBALL_ROUTE_CHILD
#undef DT_DRV_COMPAT
