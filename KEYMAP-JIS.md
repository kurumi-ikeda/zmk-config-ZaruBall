# ZaruBall v3.x: Windows JIS固定版

運用ブランチは `ZaruBall-v3.x`。GitHub Actions の **ZaruBall v3.x firmware** が、毎回 1 個の `firmware` ZIP を作ります。

- `ZaruBall-v3x-right-JIS.uf2`：右側用。Windowsが日本語106/109配列のまま、物理キーのUS印字に合わせる固定版です。USとの自動切替はありません。
- `ZaruBall-v3x-left-common.uf2`：既存設定の左側用。右側のキーマップ更新だけなら左側は書き換えません。
- `settings_reset.uf2`：復旧用途。通常の書き換えでは使いません。

Keymap Editorで今後編集するのは、`ZaruBall-v3.x` の `config/ZaruBall.keymap` です。生成されたファイルは編集不要です。Bluetoothは Adjust + 1〜5 が既存5枠、Adjust + Q/W/E/R/T が6〜10枠です。Keymap EditorのBluetooth選択メニューに追加枠がない場合、その割り当てはソースで変更してください。

Windowsのメモ帳で日本語入力をオフにして、`Shift+1〜0` が `!@#$%^&*()` になるか、Pの隣の角括弧キーが `[` になるか確認します。両キーはZaruBall側で押してください。既存のペアリングやOSの設定を変える必要はありません。元に戻す場合に備えて以前の右側UF2を保管してください。ソースの統合を戻すには、その統合コミットをrevertしてください。

WSL/ローカルビルドでは ZMK v0.3 の west 環境を準備したうえで、`python3 -B -m unittest discover -s tools -v` と `bash tools/build-layout.sh PATH_TO_WEST_WORKSPACE` を実行できます。
