from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.views.decorators.http import require_safe


ORIGIN = 'https://papple23g-ahkcompiler.herokuapp.com'
PAGES = {
    'ahkblockly': ('AHK 積木語法產生器', '用 Blockly 積木組合熱鍵、動作與流程，轉成 AutoHotkey v1.1 腳本，也可儲存 XML 繼續編輯。'),
    'ahktool': ('AHK 填表語法產生器', '選擇快捷鍵、填入動作參數，即可產生及複製 AutoHotkey v1.1 語法。'),
    'faq': ('AutoHotkey 語法產生器常見問題', '查詢 v1.1 與 v2 的相容性、常見語法錯誤、快捷鍵範例及離線版用法。'),
    'about': ('關於 Papple Studio 與 AHK 語法產生器', '認識積木與填表工具的用途，查閱原始碼、授權與作者聯絡方式。'),
    'updateDiary': ('AHK 積木與填表工具更新日誌', '分別查閱 AHK 積木與填表工具的版本、功能異動與修正紀錄。'),
    'privacy': ('AHK 語法產生器隱私權說明', '了解工具、分析、留言與編譯服務如何使用資料。'),
}


@require_safe
def search_sitemap(request: HttpRequest) -> HttpResponse:
    return render(request, 'sitemap.xml', {'origin': ORIGIN, 'pages': PAGES},
                  content_type='application/xml')
