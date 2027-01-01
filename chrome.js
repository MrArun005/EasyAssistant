// Executed by osascript -l JavaScript. All input is JSON data.
function run(argv) {
    const p = JSON.parse(argv[0]);
    const chrome = Application("com.google.Chrome");
    if (!chrome.running()) throw Error("Open Google Chrome first");
    function tabs() {
        const rows = [];
        for (const w of chrome.windows()) {
            if (w.mode() !== "normal") continue;
            const list = w.tabs();
            for (let i = 0; i < list.length; i++) {
                const t = list[i];
                rows.push({window: String(w.id()), tab: String(t.id()), title: t.title(),
                    url: t.url(), selected: w.activeTabIndex() === i+1});
            }
        }
        return rows;
    }
    if (p.action === "list") return JSON.stringify(tabs());
    if (p.action === "open") {
        const normal = chrome.windows().filter(w => w.mode() === "normal");
        let w;
        if (normal.length) {
            w = normal[0];
            w.tabs.push(chrome.Tab({url:p.url}));
            w.activeTabIndex = w.tabs.length;
        } else {
            w = chrome.Window();
            chrome.windows.push(w);
            w = chrome.windows[0];
            w.activeTab.url = p.url;
        }
        w.index = 1;
        chrome.activate();
        return JSON.stringify({requested:p.url, tab:String(w.activeTab.id()), observed:w.activeTab.url()});
    }
    for (const w of chrome.windows()) {
        if (w.mode() !== "normal" || String(w.id()) !== p.window) continue;
        const list = w.tabs();
        for (let i=0; i<list.length; i++) {
            if (String(list[i].id()) !== p.tab) continue;
            const t = w.tabs.byId(Number(p.tab));
            if (t.url() !== p.url) throw Error("URL changed. Refresh the tab list.");
            if (p.action === "close") {
                t.close();
                delay(0.25);
                return JSON.stringify({closed: !tabs().some(r => r.tab === p.tab)});
            }
            if (p.action === "reload") {
                t.reload();
                return JSON.stringify({reloadRequested:p.tab});
            }
            if (p.action === "focus") {
                w.activeTabIndex = i+1;
                w.index = 1;
                chrome.activate();
                return JSON.stringify({focused: String(w.activeTab.id()) === p.tab && w.index() === 1});
            }
        }
    }
    throw Error("Tab missing. Refresh the tab list.");
}
