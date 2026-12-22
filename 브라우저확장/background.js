// 마르크다운 브라우저 확장
// PDF 페이지/PDF 링크를 우클릭 → "마르크다운" 을 누르면
// 컴퓨터의 마르크다운 앱(mdconv: 주소로 등록됨)에 PDF 주소를 넘겨 변환합니다.

const isPdf = (url) => {
  if (!url) return false;
  try {
    const u = new URL(url);
    return /\.pdf$/i.test(decodeURIComponent(u.pathname)) || /[?&](file|src|url)=[^&]*\.pdf/i.test(u.search);
  } catch (e) { return false; }
};

// Edge/Chrome 의 PDF 뷰어 주소에서 원래 PDF 주소 꺼내기
const realPdfUrl = (url) => {
  try {
    const u = new URL(url);
    for (const k of ["src", "file", "url"]) {
      const v = u.searchParams.get(k);
      if (v && /\.pdf/i.test(v)) return v;
    }
  } catch (e) {}
  return url;
};

// 아이콘 위에 잠깐 표시 (OK = 보냄, PDF? = PDF 가 아님)
function badge(tabId, text, color) {
  chrome.action.setBadgeBackgroundColor({ tabId, color });
  chrome.action.setBadgeText({ tabId, text });
  setTimeout(() => chrome.action.setBadgeText({ tabId, text: "" }), 4000);
}

function send(tabId, pdfUrl) {
  const target = "mdconv:" + encodeURIComponent(realPdfUrl(pdfUrl));
  // 외부 프로그램 열기 (브라우저가 "마르크다운 열기?" 확인을 물어볼 수 있음)
  chrome.tabs.update(tabId, { url: target });
  badge(tabId, "OK", "#2E7D32");
}

chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.removeAll(() => {
    chrome.contextMenus.create({
      id: "md-page", title: "마르크다운 (이 PDF를 .md로 변환)",
      contexts: ["page", "frame", "selection"],
      documentUrlPatterns: ["*://*/*.pdf", "*://*/*.PDF", "*://*/*.pdf?*", "*://*/*.pdf#*", "file:///*"]
    });
    chrome.contextMenus.create({
      id: "md-link", title: "마르크다운 (링크된 PDF를 .md로 변환)",
      contexts: ["link"],
      targetUrlPatterns: ["*://*/*.pdf", "*://*/*.PDF", "*://*/*.pdf?*", "*://*/*.pdf#*", "file:///*.pdf", "file:///*.PDF"]
    });
  });
});

chrome.contextMenus.onClicked.addListener((info, tab) => {
  const url = info.menuItemId === "md-link" ? info.linkUrl : (info.frameUrl || info.pageUrl);
  if (tab && url && isPdf(realPdfUrl(url))) send(tab.id, url);
});

// 툴바의 마르크다운 아이콘을 눌러도 지금 탭의 PDF 를 변환
// (엣지·크롬 기본 PDF 뷰어에서는 우클릭 메뉴에 확장 항목이 안 나오므로 이것이 기본 방법)
// 툴바 아이콘 클릭 또는 Alt+Shift+M
chrome.action.onClicked.addListener((tab) => {
  if (!tab) return;
  const url = tab.url || tab.pendingUrl || "";
  if (isPdf(url) || isPdf(realPdfUrl(url))) send(tab.id, url);
  else badge(tab.id, "PDF?", "#C62828");
});
