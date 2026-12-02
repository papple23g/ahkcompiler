(function () {
    'use strict';
    const region = document.getElementById('ahk-ad');
    if (!region) return;
    const location = window.location;
    const slot = region.dataset.adSlot;
    if (location.protocol !== 'https:' || location.hostname !== 'papple23g-ahkcompiler.herokuapp.com' ||
        !/^\/(ahkblockly|ahktool)\/?$/.test(location.pathname) || !/^\d+$/.test(slot)) return;
    // 只在說明欄位於工具右側的寬螢幕投放（與版面的 911 px 分界互補）；窄螢幕不載入廣告程式。
    const wideScreen = window.matchMedia('(min-width: 912px)');

    function initialize() {
        const column = document.getElementById('ahk_help_column');
        const frame = column && column.querySelector('iframe');
        if (!frame) return;
        readyObserver.disconnect();
        column.insertBefore(region, column.firstChild);
        let ad;
        let scriptReady = false;
        let pushed = false;
        let failed = false;
        let timeout;
        let statusObserver;
        function hide() {
            failed = true;
            region.hidden = true;
            clearTimeout(timeout);
            statusObserver.disconnect();
            sizeObserver.disconnect();
        }

        function update() {
            if (failed) return;
            region.hidden = !wideScreen.matches || frame.getBoundingClientRect().width < 300;
            if (region.hidden) return;
            if (!ad) {
                ad = document.createElement('ins');
                ad.className = 'adsbygoogle';
                ad.style.cssText = 'display:inline-block;width:300px;height:250px';
                ad.dataset.adClient = 'ca-pub-3626951597834728';
                ad.dataset.adSlot = slot;
                region.appendChild(ad);
                statusObserver = new MutationObserver(function () {
                    const status = ad.getAttribute('data-ad-status');
                    if (status === 'unfilled') hide();
                    if (status === 'filled') {
                        clearTimeout(timeout);
                        statusObserver.disconnect();
                    }
                });
                statusObserver.observe(ad, {attributes: true, attributeFilter: ['data-ad-status']});
                // ponytail: 20 秒未填充就收起；不重試、不自動刷新廣告。
                timeout = setTimeout(hide, 20000);
                const script = document.createElement('script');
                script.async = true;
                script.crossOrigin = 'anonymous';
                script.src = 'https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-3626951597834728';
                script.onerror = hide;
                script.onload = function () {
                    scriptReady = true;
                    update();
                };
                document.head.appendChild(script);
            }
            if (scriptReady && !pushed) {
                pushed = true;
                try {
                    (window.adsbygoogle = window.adsbygoogle || []).push({});
                } catch (_) {
                    hide();
                }
            }
        }
        const sizeObserver = new ResizeObserver(update);
        sizeObserver.observe(frame);
        wideScreen.addEventListener('change', update);
        update();
    }

    // 說明欄由 Brython 在頁面載入後建立。
    const readyObserver = new MutationObserver(initialize);
    readyObserver.observe(document.getElementById('div_subMainPage'), {childList: true, subtree: true});
    initialize();
}());
