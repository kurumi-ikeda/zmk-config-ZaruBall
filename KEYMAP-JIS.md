## ZaruBall v3.x: US/JIS 運用

対象は `ZaruBall-v3.x` の既存設定（`b85c328` が基点）。同じ物理キーで、USホストとWindowsの日本語106/109キーボード設定のホストに同じUS記号を送るため、**右側のファームウェアを US / JIS の2種類**にする。自動切替ではない。US/JIS両方のPCを頻繁に行き来する場合は、許されるならOS側のハードウェア配列を両方USに揃えてUS版だけを使うほうが簡単。

### Keymap Editorでの今後の変更

1. [Keymap Editor](https://nickcoutsos.github.io/keymap-editor/) で普段どおり `config/ZaruBall.keymap` を編集する。編集対象は `config` を含む **v3.xの作業・運用ブランチ**。生成物に手を入れない。`config/info.json` も従来どおり。
2. JIS版をビルドするときは `tools/generate_jis.py` が最新の原本から変換する。記号の配置を変えるたびに2つのマップを手で直す必要はない。未対応のカスタム動作・コード（独自マクロや別の `&mt` など）で記号を追加した場合は、変換とテストの対象に加える。
3. GitHubに反映する場合も、元のUSビルドは既存Workflowのまま。追加の **ZaruBall v3.x JIS** Workflowが同じコミットの原本からJIS版を作る。この作業ではGitHubにpushしていない。

### WSLでビルド・テスト

ZMK v0.3 の west ワークスペースと Zephyr SDK（ARM）を用意し、その環境の `west` と `python` をPATHに入れる。既存WSL環境なら以下。

```bash
build="$HOME/development/zaru-dot-build-20261210"
export PATH="$build/.venv/bin:$build/protoc-25.3/bin:$PATH"
export ZEPHYR_TOOLCHAIN_VARIANT=zephyr
export ZEPHYR_SDK_INSTALL_DIR="$build/sdk-download/zephyr-sdk-0.16.8"
python -B -m unittest discover -s tools -v
bash tools/build-layout.sh "$build" all
```

`all` は左側共通、右US、右JISを新しい出力先に作る。`us` と `jis` も指定できる。右側のキーマップだけを替える場合、同じ v3.x 基点の左側は共通。PC・分割キーボードの実機書き込みは未実施。別のZaruBall派生版や旧世代への書き込みには使わない。

### 実機での確認と戻し方

- 書き込む前に以前のUF2を確保する。WindowsのホストがJIS 106/109なら右JIS、US 101/102なら右USを選ぶ。物理的な左右ボードと対応するファイルを取り違えない。まず、現状の左側が対応バージョンだと確認する。
- メモ帳でIMEをオフにし、Shiftなし・左Shift・右Shift・SandS Shiftで `@ ^ & * ( ) _ = + [ ] { } : ' "`、バッククォート、チルダ、バックスラッシュ、縦棒を確認。JISではバックスラッシュがフォントにより円記号風に見えることがあるので、必要なら文字コードが U+005C であることを確認する。
- バックスラッシュの長押しで既存レイヤー、既存のタップ／マウスコンボ、スクロール、Bluetooth切替も確認。JIS版では記号のHIDキー位置を変えるので、Ctrl/Alt/Winと記号のアプリ独自ショートカットが同じになるとは限らない。複数の記号を重ね打ちした場合やIMEオンの挙動は別に確認する。
- 元に戻すなら、確保した旧UF2（または右US版）を同じ右側に書き戻す。最初から `settings_reset` は使わない。ZMK Studioで保存したマップやペアリングに関わるため、初期化が必要な場合だけ実施する。

変換表の参照: [Microsoft Japanese 106の文字出力](https://github.com/microsoft/Windows-driver-samples/blob/main/input/layout/fe_kbds/jpn/106/kbd106.c)、[QMK Japanese HID対応](https://github.com/qmk/qmk_firmware/blob/master/quantum/keymap_extras/keymap_japanese.h)、[ZMK 0.3 Mod-Morph](https://v0-3-branch.zmk.dev/docs/keymaps/behaviors/mod-morph)。
