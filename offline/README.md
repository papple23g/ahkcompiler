# 離線版第三方檔案

`vendor/` 的檔案原樣放入離線包，SHA-256 記在 [`vendor.sha256`](vendor.sha256)；內容或清單不符時匯出器會停止。

| 檔案 | 版本與來源 |
| --- | --- |
| `lib/brython.min.js`、`lib/brython_stdlib.js` | Brython 3.11.3，官方儲存庫提交 [`fabcd4e`](https://github.com/brython-dev/brython/tree/fabcd4e3c908317384873f3461b27bf623938455) 的 `www/src/` |
| `lib/w3.css` | W3.CSS 4.15，<https://www.w3schools.com/w3css/4/w3.css>（W3Schools 說明可下載於本機使用） |
| `LICENSES/Brython-3.11.3.txt` | 同上 Brython 提交的 `LICENCE.txt` |
| `LICENSES/Blockly-2.20190722.0.txt` | Blockly 提交 [`d471f51`](https://github.com/RaspberryPiFoundation/blockly/tree/d471f5104539843cb2912c2749600c8a80f0cdbe) 的 `LICENSE` |

Blockly 程式內嵌於樣板；圖示、游標與音效直接取自 `static/blockly/media/`（含其授權檔），與線上版共用。
