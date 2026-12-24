import ctypes
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
import wave
from array import array
from functools import lru_cache
from pathlib import Path
from urllib.parse import parse_qsl, quote_plus, urlencode, urlparse, urlunparse


def _configure_webgpu_flags():
    """Включает WebGPU и не даёт blocklist отключить GPU до запуска Qt WebEngine."""
    current = os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "")
    tokens = current.split()
    features = []
    keep = []
    for token in tokens:
        if token.startswith("--enable-features="):
            features.extend(x for x in token.split("=", 1)[1].split(",") if x)
        else:
            keep.append(token)
    for flag in ("--enable-unsafe-webgpu", "--ignore-gpu-blocklist", "--allow-file-access-from-files"):
        if flag not in keep:
            keep.append(flag)
    for feature in ("WebGPU", "WebGPUService", "WebGPUDeveloperFeatures"):
        if feature not in features:
            features.append(feature)
    if features:
        keep.append("--enable-features=" + ",".join(features))
    os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = " ".join(keep)


_configure_webgpu_flags()

from PyQt6.QtCore import QEvent, QObject, QPoint, QPointF, QRect, QRectF, QSize, QStandardPaths, Qt, QTimer, QUrl, QUrlQuery, pyqtSignal
from PyQt6.QtGui import (
    QAction, QActionGroup, QColor, QCursor, QDesktopServices, QFont, QIcon, QKeySequence,
    QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QShortcut, QSyntaxHighlighter,
    QTextCharFormat,
)
from PyQt6.QtNetwork import (
    QHttpMultiPart, QHttpPart, QNetworkAccessManager, QNetworkReply, QNetworkRequest,
)
from PyQt6.QtWebEngineCore import (
    QWebEngineContextMenuRequest, QWebEngineDownloadRequest, QWebEnginePage, QWebEngineProfile,
    QWebEngineScript, QWebEngineSettings, QWebEngineUrlRequestInfo, QWebEngineUrlRequestInterceptor,
)

try:
    from PyQt6.QtWebEngineCore import QWebEnginePermission
except ImportError:  # старая версия Qt: управление разрешениями недоступно
    QWebEnginePermission = None
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import (
    QAbstractButton, QApplication, QButtonGroup, QCheckBox, QComboBox, QDialog, QDockWidget, QFileDialog, QFrame,
    QGridLayout, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QMainWindow, QMenu, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton,
    QScrollArea, QSizePolicy, QSlider, QStackedWidget, QTabBar, QTabWidget, QTextEdit, QToolBar,
    QToolButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

# ---------- Версия ----------
# Версия программы. При выпуске новой версии меняй её здесь
# и в строке AppVersion файла surf_installer.iss.
APP_VERSION = "1.5.7"

# Страница новых версий surf (открывается из раздела «Обновления» в настройках)
RELEASES_URL = "https://github.com/fusiooon-gif/surf-browser/releases/tag/surf"

SEARCH_URL = "https://www.google.com/search?q="

# Данные сохраняются в папке ~/.surf (создаётся автоматически)
DATA_DIR = Path.home() / ".surf"
SHORTCUTS_FILE = DATA_DIR / "shortcuts.json"
SETTINGS_FILE = DATA_DIR / "settings.json"

DEFAULT_SHORTCUTS = [
    {"name": "YouTube", "url": "https://www.youtube.com"},
    {"name": "GitHub", "url": "https://github.com"},
    {"name": "Wikipedia", "url": "https://www.wikipedia.org"},
    {"name": "Reddit", "url": "https://www.reddit.com"},
]
DEFAULT_SETTINGS = {
    "winter": False,
    "translate_lang": "ru",
    "download_dir": "",
    "ai_provider": "groq",
    "ai_keys": {},
    "ai_models": {},
    "ai_base_url": "",
    "voice_key": "",
    "voice_lang": "",
    "search_engine": "google",
    "timezone": "",
    "hour12": False,
    "bg_type": "none",
    "bg_value": "",
    "bg_dim": 25,
    "ai_mode": False,
    "vault_offer_save": True,
    "vault_autofill": True,
    "vault_autolock_min": 15,
    "vault_never": [],
    # ---------- Блокировщик рекламы ----------
    "adblock_enabled": True,
    "adblock_hide": True,
    # ---------- Автоочистка cookies ----------
    "auto_cookie_clean_enabled": False,
    "auto_cookie_clean_minutes": 30,
    "auto_cookie_clean_extras": False,
    # ---------- Приватность ----------
    "privacy_block_trackers": True,
    "privacy_block_third_party": False,
    "privacy_block_3p_cookies": True,
    "privacy_strip_params": True,
    "privacy_https_only": False,
    "privacy_no_referrer": True,
    "privacy_dnt": True,
    "privacy_gpc": True,
    "privacy_fingerprint": True,
    "privacy_spoof_tz": False,
    "privacy_spoof_lang": False,
    "privacy_block_webgl": False,
    "privacy_block_webrtc": True,
    "privacy_block_clipboard": True,
    "privacy_block_dns_prefetch": True,
    "privacy_block_ping": True,
    "privacy_block_js": False,
    "privacy_block_images": False,
    "privacy_auto_deny": False,
    "privacy_ua": "desktop",
    "privacy_session_cookies": False,
    "privacy_memory_cache": False,
    "privacy_clean_exit": False,
    "privacy_wipe_exit": False,
}

# Быстрый пресет «Максимум приватности» (кнопка в разделе «Приватность»).
PRIVACY_PRESET = {
    "adblock_enabled": True,
    "adblock_hide": True,
    "privacy_block_trackers": True,
    "privacy_block_third_party": True,
    "privacy_block_3p_cookies": True,
    "privacy_strip_params": True,
    "privacy_https_only": True,
    "privacy_no_referrer": True,
    "privacy_dnt": True,
    "privacy_gpc": True,
    "privacy_fingerprint": True,
    "privacy_spoof_tz": True,
    "privacy_spoof_lang": True,
    "privacy_block_webgl": True,
    "privacy_block_webrtc": True,
    "privacy_block_clipboard": True,
    "privacy_block_dns_prefetch": True,
    "privacy_block_ping": True,
    "privacy_block_js": False,
    "privacy_block_images": False,
    "privacy_auto_deny": True,
    "privacy_ua": "desktop",
    "privacy_session_cookies": True,
    "privacy_memory_cache": True,
    "privacy_clean_exit": True,
    "privacy_wipe_exit": True,
}

# Пресет «Баланс»: обычная приватность без жёстких ограничений.
PRIVACY_BALANCE_PRESET = {
    "adblock_enabled": True,
    "adblock_hide": True,
    "auto_cookie_clean_enabled": False,
    "auto_cookie_clean_minutes": 30,
    "auto_cookie_clean_extras": False,
    "privacy_block_trackers": True,
    "privacy_block_third_party": False,
    "privacy_block_3p_cookies": True,
    "privacy_strip_params": True,
    "privacy_https_only": False,
    "privacy_no_referrer": False,
    "privacy_dnt": True,
    "privacy_gpc": True,
    "privacy_fingerprint": False,
    "privacy_spoof_tz": False,
    "privacy_spoof_lang": False,
    "privacy_block_webgl": False,
    "privacy_block_webrtc": False,
    "privacy_block_clipboard": False,
    "privacy_block_dns_prefetch": False,
    "privacy_block_ping": True,
    "privacy_block_js": False,
    "privacy_block_images": False,
    "privacy_auto_deny": False,
    "privacy_ua": "desktop",
    "privacy_session_cookies": False,
    "privacy_memory_cache": False,
    "privacy_clean_exit": False,
    "privacy_wipe_exit": False,
}

# Стандартный десктопный User-Agent (Chrome/Windows).
DESKTOP_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

# Домены аналитики, рекламы и трекеров, которые блокируются в приватном режиме.
TRACKER_DOMAINS = frozenset({
    "google-analytics.com", "googletagmanager.com", "googletagservices.com",
    "doubleclick.net", "googleadservices.com", "googlesyndication.com",
    "adservice.google.com", "2mdn.net", "google-analytics.l.google.com",
    "scorecardresearch.com", "quantserve.com", "quantcount.com",
    "criteo.com", "criteo.net", "taboola.com", "outbrain.com",
    "adnxs.com", "rubiconproject.com", "pubmatic.com", "openx.net",
    "casalemedia.com", "mathtag.com", "demdex.net", "omtrdc.net", "adobedtm.com",
    "hotjar.com", "fullstory.com", "mouseflow.com", "clarity.ms", "inspectlet.com",
    "mc.yandex.ru", "metrika.yandex.ru", "an.yandex.ru", "adfox.ru", "adfox.yandex.ru",
    "top-fwz1.mail.ru", "top.mail.ru", "rating.mail.ru", "tns-counter.ru", "mediascope.net",
    "connect.facebook.net", "pixel.facebook.com", "ads.facebook.com", "analytics.facebook.com",
    "ads.linkedin.com", "snap.licdn.com", "analytics.twitter.com", "static.ads-twitter.com",
    "adsrvr.org", "adform.net", "flashtalking.com", "media.net", "amazon-adsystem.com",
    "moatads.com", "indexww.com", "adsafeprotected.com", "doubleverify.com",
    "serving-sys.com", "krxd.net", "bluekai.com", "exelator.com", "agkn.com",
    "everesttech.net", "mc.yandex.com", "webvisor.com", "clicktale.net",
    "luckyorange.com", "statcounter.com", "histats.com", "addthis.com", "sharethis.com",
    "onesignal.com", "pushengage.com", "izooto.com", "yandexmetrica.com",
})

# Домены рекламных сетей и баннеров для блокировщика рекламы.
AD_DOMAINS = frozenset({
    "doubleclick.net", "googlesyndication.com", "googleadservices.com", "googletagservices.com",
    "adservice.google.com", "ads.google.com", "2mdn.net", "googleads.g.doubleclick.net",
    "pagead2.googlesyndication.com", "adclick.g.doubleclick.net", "ad.doubleclick.net",
    "ads.yahoo.com", "advertising.com", "adtech.de", "adtechus.com", "atwola.com",
    "yieldmanager.com", "adroll.com", "adnxs.com", "adsrvr.org", "adform.net", "adform.com",
    "amazon-adsystem.com", "assoc-amazon.com", "serving-sys.com", "mediaplex.com", "atdmt.com",
    "criteo.com", "criteo.net", "taboola.com", "outbrain.com", "revcontent.com", "mgid.com",
    "pubmatic.com", "rubiconproject.com", "openx.net", "casalemedia.com", "mathtag.com",
    "demdex.net", "omtrdc.net", "adobedtm.com", "flashtalking.com", "media.net",
    "moatads.com", "doubleverify.com", "adsafeprotected.com", "indexww.com", "yieldmo.com",
    "smartadserver.com", "teads.tv", "spotxchange.com", "tremorhub.com", "lijit.com",
    "smaato.net", "inmobi.com", "applovin.com", "adcolony.com", "vungle.com", "chartboost.com",
    "ads.linkedin.com", "ads.twitter.com", "static.ads-twitter.com", "ads.tiktok.com",
    "business-api.tiktok.com", "ads.pinterest.com", "ads.reddit.com", "alb.reddit.com",
    "ads.facebook.com", "pixel.facebook.com", "connect.facebook.net",
    "ads.microsoft.com", "bat.bing.com",
    "adriver.ru", "adfox.ru", "adfox.yandex.ru", "an.yandex.ru", "ads.yandex.ru",
    "yabs.yandex.ru", "yabs.ru", "kadam.net", "gnezdo.ru", "mrads.ru", "luckyads.pro",
    "adlabs.ru", "admitad.com", "top-fwz1.mail.ru", "r.mail.ru", "ads.mail.ru",
    "ad.mail.ru", "ads.vk.com", "ad.vk.com", "rtb.vk.com", "adspay.ru",
    "directadvert.ru", "marketgid.com", "gogler.ru", "propellerads.com",
    "propellerpops.com", "popads.net", "popcash.net", "adcash.com", "exoclick.com",
    "juicyads.com", "trafficjunky.com", "clickadu.com", "hilltopads.net", "adsterra.com",
    "plista.com", "zergnet.com", "content.ad", "bidswitch.net", "contextweb.com",
    "gumgum.com", "improvedigital.com", "mediamath.com", "33across.com", "bidr.io",
    "adition.com", "adscale.de", "stickyadstv.com", "tremorvideo.com", "springserve.com",
    "nativo.com", "sharethrough.com", "triplelift.com", "undertone.com",
    "indexexchange.com", "loopme.com", "yieldlab.net", "360yield.com",
    "conversantmedia.com", "datonics.com", "eyeota.net", "zeotap.com",
    "id5-sync.com", "crwdcntrl.net", "rlcdn.com",
})

# Характерные фрагменты URL рекламных запросов (проверяются только для сторонних запросов).
AD_URL_KEYWORDS = (
    "/pagead/", "/pagead2/", "/adserver/", "/adservice/", "/ads/", "/ads.", "/ads_",
    "/adframe/", "/adframe.", "/adv/", "/advert/", "/adverts/", "/advertising/",
    "/advertisement/", "/advertisements/", "/ad_click", "/adclick", "/adsbygoogle",
    "/ads.js", "/ads.min.js", "/prebid", "/popunder", "/adfox", "/adriver",
    "/directadvert", "/marketgid", "/banner_ad", "/banner-ad", "/ad-banner",
    "/ad_banner", "/googleads", "/doubleclick/", "/adview", "/ad-iframe", "/ad_iframe",
)

# Метки слежки в адресах, которые вырезаются из ссылок.
TRACKING_PARAMS = frozenset({
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content", "utm_id",
    "utm_name", "utm_cid", "utm_reader", "utm_referrer", "utm_social", "utm_social_type",
    "fbclid", "gclid", "gclsrc", "dclid", "msclkid", "yclid", "ysclid", "_openstat",
    "mc_cid", "mc_eid", "igshid", "twclid", "ttclid", "vkclid", "wbraid", "gbraid",
    "spm", "scm", "ref_src", "ref_url", "si",
})

_ACTIVE_SETTINGS = None
_PRIVACY_INTERCEPTOR = None
_DEFAULT_UA = None
WIPE_FLAG = DATA_DIR / ".wipe_profile"


def set_active_settings(settings):
    global _ACTIVE_SETTINGS
    _ACTIVE_SETTINGS = settings


def active_settings():
    if _ACTIVE_SETTINGS is not None:
        return _ACTIVE_SETTINGS
    return load_settings()


@lru_cache(maxsize=4096)
def _site_key(host):
    """Упрощённый «основной домен»: a.b.example.co.uk -> example.co.uk."""
    host = (host or "").lower().rstrip(".")
    if not host or ":" in host or re.fullmatch(r"[\d.]+", host):
        return host
    parts = host.split(".")
    if len(parts) >= 3 and len(parts[-1]) == 2 and parts[-2] in (
            "co", "com", "org", "net", "gov", "edu", "ac", "pp", "msk", "spb"):
        return ".".join(parts[-3:])
    return ".".join(parts[-2:]) if len(parts) >= 2 else host


@lru_cache(maxsize=4096)
def _is_tracker_host(host):
    host = (host or "").lower().rstrip(".")
    for d in TRACKER_DOMAINS:
        if host == d or host.endswith("." + d):
            return True
    return False


@lru_cache(maxsize=4096)
def _is_ad_host(host):
    host = (host or "").lower().rstrip(".")
    for d in AD_DOMAINS:
        if host == d or host.endswith("." + d):
            return True
    return False


def _is_ad_request(url, host, rtype, first):
    """Сторонний рекламный запрос по характерному пути или поддомену."""
    try:
        RT = QWebEngineUrlRequestInfo.ResourceType
        if rtype == RT.ResourceTypeMainFrame:
            return False
        if not first or _site_key(host) == _site_key(first):
            return False
        lurl = url.toString().lower()
        if any(part in lurl for part in AD_URL_KEYWORDS):
            return True
        labels = host.split(".")
        if len(labels) > 2 and labels[0] in (
                "ads", "ad", "advert", "advertising", "banner", "banners", "promo", "pop", "click"):
            return True
        return False
    except Exception:
        return False


@lru_cache(maxsize=1024)
def _is_local_host(host):
    h = (host or "").lower()
    return (h in ("localhost", "127.0.0.1", "::1") or h.endswith(".localhost")
            or h.endswith(".local") or bool(re.fullmatch(r"[\d.]+", h)))


def _strip_tracking_params(url):
    """Возвращает QUrl без меток слежки или None, если чистить нечего."""
    try:
        q = QUrlQuery(url)
        items = q.queryItems(QUrl.ComponentFormattingOption.FullyDecoded)
        kept = [(k, v) for k, v in items if k.lower() not in TRACKING_PARAMS]
        if len(kept) == len(items):
            return None
        nq = QUrlQuery()
        for k, v in kept:
            nq.addQueryItem(k, v)
        cleaned = QUrl(url)
        cleaned.setQuery(nq)
        return cleaned
    except Exception:
        return None


class PrivacyInterceptor(QWebEngineUrlRequestInterceptor):
    """Перехват запросов: блокировка трекеров, чистка ссылок и приватные заголовки."""

    def __init__(self):
        super().__init__()
        self.cfg = {}

    def set_config(self, settings):
        self.cfg = dict(settings)

    def interceptRequest(self, info):
        try:
            c = self.cfg
            if not c:
                return
            url = info.requestUrl()
            scheme = url.scheme().lower()
            if scheme not in ("http", "https"):
                return
            host = (url.host() or "").lower()
            rtype = info.resourceType()
            RT = QWebEngineUrlRequestInfo.ResourceType
            first_url = info.firstPartyUrl()
            first = (first_url.host() or "").lower() if first_url.isValid() else ""

            # Только HTTPS: переводим http-переходы на https
            if (c.get("privacy_https_only", False) and scheme == "http" and host
                    and not _is_local_host(host) and url.port() in (-1, 80)
                    and rtype in (RT.ResourceTypeMainFrame, RT.ResourceTypeSubFrame)):
                secure = QUrl(url)
                secure.setScheme("https")
                if secure.port() == 80:
                    secure.setPort(-1)
                info.redirect(secure)
                return

            # Блокировка трекеров и рекламы
            if c.get("privacy_block_trackers", True) and _is_tracker_host(host):
                info.block(True)
                return

            # Блокировщик рекламы: рекламные сети, баннеры и сторонние рекламные запросы
            if c.get("adblock_enabled", True):
                if _is_ad_host(host) or _is_ad_request(url, host, rtype, first):
                    info.block(True)
                    return

            # Блокировка ping-атрибутов ссылок
            if c.get("privacy_block_ping", True) and rtype == RT.ResourceTypePing:
                info.block(True)
                return

            # Полная блокировка сторонних запросов
            if (c.get("privacy_block_third_party", False) and first
                    and rtype != RT.ResourceTypeMainFrame
                    and _site_key(host) != _site_key(first)):
                info.block(True)
                return

            # Чистка меток слежки в GET-ссылках
            if c.get("privacy_strip_params", True) and url.hasQuery():
                method = info.requestMethod()
                if isinstance(method, (bytes, bytearray)):
                    method = bytes(method).decode("latin-1", "ignore")
                if str(method).upper() == "GET":
                    cleaned = _strip_tracking_params(url)
                    if cleaned is not None:
                        info.redirect(cleaned)
                        return

            # Приватные заголовки
            if c.get("privacy_dnt", True):
                info.setHttpHeader(b"DNT", b"1")
            if c.get("privacy_gpc", True):
                info.setHttpHeader(b"Sec-GPC", b"1")
            if c.get("privacy_no_referrer", True):
                info.setHttpHeader(b"Referer", b"")
            if c.get("privacy_spoof_lang", False):
                info.setHttpHeader(b"Accept-Language", b"en-US,en;q=0.9")
            if c.get("privacy_ua", "desktop") == "desktop":
                info.setHttpHeader(b"User-Agent", DESKTOP_UA.encode("utf-8"))
        except Exception:
            pass


def _privacy_cookie_filter(req):
    try:
        cfg = active_settings()
        if cfg.get("privacy_block_3p_cookies", True):
            third = req.thirdParty
            if callable(third):
                third = third()
            if third:
                return False
        return True
    except Exception:
        return True


PRIVACY_JS = r"""
(function () {
  try {
    if (location.protocol !== 'http:' && location.protocol !== 'https:') return;
    var def = function (obj, prop, getter) {
      try { Object.defineProperty(obj, prop, { get: getter, configurable: true }); } catch (e) {}
    };
    def(Navigator.prototype, 'hardwareConcurrency', function () { return 4; });
    def(Navigator.prototype, 'deviceMemory', function () { return 8; });
    def(Navigator.prototype, 'platform', function () { return 'Win32'; });
    def(Navigator.prototype, 'vendor', function () { return 'Google Inc.'; });
    def(Navigator.prototype, 'language', function () { return '__LANG__'; });
    def(Navigator.prototype, 'languages', function () { return __LANGS__; });
    def(Navigator.prototype, 'doNotTrack', function () { return '1'; });
    def(Navigator.prototype, 'webdriver', function () { return false; });
    try { Object.defineProperty(Navigator.prototype, 'plugins', { get: function () { return []; }, configurable: true }); } catch (e) {}
    try { Object.defineProperty(Navigator.prototype, 'mimeTypes', { get: function () { return []; }, configurable: true }); } catch (e) {}
    try {
      var origToDataURL = HTMLCanvasElement.prototype.toDataURL;
      HTMLCanvasElement.prototype.toDataURL = function () {
        try {
          var ctx = this.getContext('2d');
          if (ctx && this.width && this.height) {
            var w = Math.min(this.width, 16), h = Math.min(this.height, 16);
            var img = ctx.getImageData(0, 0, w, h);
            for (var i = 0; i < img.data.length; i += 4) {
              img.data[i] = (img.data[i] + 1) & 255;
            }
            ctx.putImageData(img, 0, 0);
          }
        } catch (e) {}
        return origToDataURL.apply(this, arguments);
      };
    } catch (e) {}
    try {
      var patchGL = function (proto) {
        if (!proto) return;
        var orig = proto.getParameter;
        proto.getParameter = function (p) {
          if (p === 37445) return 'Google Inc.';
          if (p === 37446) return 'ANGLE (Intel, Intel(R) UHD Graphics, OpenGL 4.1)';
          return orig.apply(this, arguments);
        };
      };
      patchGL(window.WebGLRenderingContext && WebGLRenderingContext.prototype);
      patchGL(window.WebGL2RenderingContext && WebGL2RenderingContext.prototype);
    } catch (e) {}
__TZ__
  } catch (e) {}
})();
"""

PRIVACY_JS_TZ = r"""
    try {
      var resolved = Intl.DateTimeFormat.prototype.resolvedOptions;
      Intl.DateTimeFormat.prototype.resolvedOptions = function () {
        var o = resolved.apply(this, arguments);
        try { o.timeZone = 'UTC'; } catch (e) {}
        return o;
      };
      Date.prototype.getTimezoneOffset = function () { return 0; };
    } catch (e) {}
"""


@lru_cache(maxsize=8)
def _build_privacy_js(fp, tz, spoof_lang):
    if not fp and not tz:
        return ""
    tz_code = PRIVACY_JS_TZ if tz else ""
    if not fp:
        return ("(function(){try{if(location.protocol!=='http:'&&location.protocol!=='https:')return;\n"
                + tz_code + "\n}catch(e){}})();")
    lang = "en-US" if spoof_lang else "ru-RU"
    langs = "['en-US', 'en']" if spoof_lang else "['ru-RU', 'ru', 'en-US', 'en']"
    return PRIVACY_JS.replace("__TZ__", tz_code).replace("__LANG__", lang).replace("__LANGS__", langs)


def build_privacy_js(settings):
    """Собирает скрипт защиты от отпечатка под текущие настройки (или '')."""
    return _build_privacy_js(
        bool(settings.get("privacy_fingerprint", True)),
        bool(settings.get("privacy_spoof_tz", False)),
        bool(settings.get("privacy_spoof_lang", False)),
    )


ADBLOCK_CSS = r"""
.adsbygoogle, ins.adsbygoogle, .adsbox, .ad-banner, .ad-banners, .ad-container,
.ad-wrapper, .ad-slot, .ad-slot-container, .advertisement, .advertising-block,
.advert-block, .ad-block, .ad-unit, .ad-item, .ad-box, .ad-placeholder, .ad-area,
.ad-section, .ad-label, .ad-title, .ads-container, .ads-wrapper, .ads-block, .ads-box,
.banner-ad, .banner-advert, .sponsored, .sponsored-content, .sponsored-post,
.promo-banner, .google-ad, .google-ads, .yandex-ad, .direct-ad, .video-ads,
.ytp-ad-overlay-container, .ytp-ad-module, [id^="google_ads"], [id*="google_ads"],
[data-ad], [data-ad-slot], [data-ad-client], [id^="ad-"], [id^="ads-"], [id^="ad_"],
[id^="ads_"], [class^="ad-"], [class*=" ad-"], [class^="ads-"], [class*=" ads-"],
[class*="advert"], [class*="sponsored"],
iframe[src*="doubleclick.net"], iframe[src*="googlesyndication.com"],
iframe[src*="googleadservices.com"], iframe[src*="adservice.google.com"],
iframe[src*="adnxs.com"], iframe[src*="criteo"], iframe[src*="taboola"],
iframe[src*="outbrain"], iframe[src*="an.yandex.ru"], iframe[src*="adfox.ru"],
iframe[src*="adsrvr.org"], iframe[src*="pubmatic.com"], iframe[src*="rubiconproject.com"]
{ display: none !important; visibility: hidden !important; }
"""

ADBLOCK_JS = (
    "(function(){try{"
    "if(location.protocol!=='http:'&&location.protocol!=='https:')return;"
    "if(document.getElementById('surf-adblock-style'))return;"
    "var css=__CSS__;"
    "var add=function(){if(document.getElementById('surf-adblock-style'))return;"
    "var p=document.head||document.documentElement;if(!p)return;"
    "var s=document.createElement('style');s.id='surf-adblock-style';"
    "s.type='text/css';s.appendChild(document.createTextNode(css));p.appendChild(s);};"
    "add();if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',add,{once:true});"
    "}catch(e){}})();"
)


@lru_cache(maxsize=1)
def build_adblock_js():
    return ADBLOCK_JS.replace("__CSS__", json.dumps(ADBLOCK_CSS))


def apply_profile_privacy(profile=None):
    """Применяет настройки приватности к профилю (живые настройки Qt WebEngine)."""
    global _PRIVACY_INTERCEPTOR, _DEFAULT_UA
    settings = active_settings()
    if profile is None:
        profile = get_profile()
    if _DEFAULT_UA is None:
        try:
            _DEFAULT_UA = profile.httpUserAgent()
        except Exception:
            _DEFAULT_UA = DESKTOP_UA
    try:
        ws = profile.settings()
        if ws is not None:
            A = QWebEngineSettings.WebAttribute
            ws.setAttribute(A.WebRTCPublicInterfacesOnly, bool(settings.get("privacy_block_webrtc", True)))
            ws.setAttribute(A.HyperlinkAuditingEnabled, not bool(settings.get("privacy_block_ping", True)))
            ws.setAttribute(A.DnsPrefetchEnabled, not bool(settings.get("privacy_block_dns_prefetch", True)))
            ws.setAttribute(A.JavascriptCanAccessClipboard, not bool(settings.get("privacy_block_clipboard", True)))
            ws.setAttribute(A.WebGLEnabled, not bool(settings.get("privacy_block_webgl", False)))
            ws.setAttribute(A.LocalContentCanAccessFileUrls, True)
            ws.setAttribute(A.LocalContentCanAccessRemoteUrls, False)
            ws.setAttribute(A.AllowGeolocationOnInsecureOrigins, False)
    except Exception:
        pass
    try:
        if settings.get("privacy_session_cookies", False):
            profile.setPersistentCookiesPolicy(QWebEngineProfile.PersistentCookiesPolicy.NoPersistentCookies)
        else:
            profile.setPersistentCookiesPolicy(QWebEngineProfile.PersistentCookiesPolicy.ForcePersistentCookies)
        profile.setHttpCacheType(
            QWebEngineProfile.HttpCacheType.MemoryHttpCache if settings.get("privacy_memory_cache", False)
            else QWebEngineProfile.HttpCacheType.DiskHttpCache)
        profile.setHttpUserAgent(
            DESKTOP_UA if settings.get("privacy_ua", "desktop") == "desktop" else _DEFAULT_UA)
        profile.setHttpAcceptLanguage(
            "en-US,en;q=0.9" if settings.get("privacy_spoof_lang", False)
            else "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7")
        if QWebEnginePermission is not None:
            profile.setPersistentPermissionsPolicy(
                QWebEngineProfile.PersistentPermissionsPolicy.StoreInMemory
                if settings.get("privacy_session_cookies", False)
                else QWebEngineProfile.PersistentPermissionsPolicy.StoreOnDisk)
    except Exception:
        pass
    try:
        if _PRIVACY_INTERCEPTOR is not None:
            _PRIVACY_INTERCEPTOR.set_config(settings)
    except Exception:
        pass
    try:
        scripts = profile.scripts()
        for old in scripts.find("surf-privacy"):
            scripts.remove(old)
        code = build_privacy_js(settings)
        if code:
            sc = QWebEngineScript()
            sc.setName("surf-privacy")
            sc.setSourceCode(code)
            sc.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
            sc.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
            sc.setRunsOnSubFrames(True)
            scripts.insert(sc)
    except Exception:
        pass
    try:
        scripts = profile.scripts()
        for old in scripts.find("surf-adblock"):
            scripts.remove(old)
        if settings.get("adblock_enabled", True) and settings.get("adblock_hide", True):
            sc = QWebEngineScript()
            sc.setName("surf-adblock")
            sc.setSourceCode(build_adblock_js())
            sc.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
            sc.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
            sc.setRunsOnSubFrames(True)
            scripts.insert(sc)
    except Exception:
        pass


def setup_profile_privacy(profile):
    global _PRIVACY_INTERCEPTOR
    try:
        _PRIVACY_INTERCEPTOR = PrivacyInterceptor()
        _PRIVACY_INTERCEPTOR.set_config(active_settings())
        profile.setUrlRequestInterceptor(_PRIVACY_INTERCEPTOR)
    except Exception:
        pass
    try:
        store = profile.cookieStore()
        if store is not None:
            store.setCookieFilter(_privacy_cookie_filter)
    except Exception:
        pass
    apply_profile_privacy(profile)


def _write_json(path, data):
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception as e:
        print("Не удалось сохранить файл:", e)


def load_shortcuts():
    try:
        data = json.loads(SHORTCUTS_FILE.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return [s for s in data if "name" in s and "url" in s]
    except Exception:
        pass
    return [dict(s) for s in DEFAULT_SHORTCUTS]


def save_shortcuts(shortcuts):
    _write_json(SHORTCUTS_FILE, shortcuts)


def load_settings():
    settings = dict(DEFAULT_SETTINGS)
    try:
        data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            settings.update(data)
    except Exception:
        pass
    set_active_settings(settings)
    return settings


def save_settings(settings):
    _write_json(SETTINGS_FILE, settings)
    set_active_settings(settings)


_PROFILE = None


def get_profile():
    """Постоянный профиль: куки и вход в аккаунты сохраняются между запусками."""
    global _PROFILE
    if _PROFILE is None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        # Если включена полная очистка при выходе, профиль стирается при следующем запуске
        try:
            if WIPE_FLAG.exists():
                for sub in ("profile", "cache"):
                    shutil.rmtree(DATA_DIR / sub, ignore_errors=True)
                WIPE_FLAG.unlink()
        except OSError:
            pass
        profile = QWebEngineProfile("surf", QApplication.instance())
        profile.setPersistentStoragePath(str(DATA_DIR / "profile"))
        profile.setCachePath(str(DATA_DIR / "cache"))
        profile.setPersistentCookiesPolicy(
            QWebEngineProfile.PersistentCookiesPolicy.ForcePersistentCookies
        )
        if QWebEnginePermission is not None:
            profile.setPersistentPermissionsPolicy(
                QWebEngineProfile.PersistentPermissionsPolicy.StoreOnDisk)
        script = QWebEngineScript()
        script.setName("surf-forms")
        script.setSourceCode(FORMS_JS)
        script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentReady)
        script.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
        script.setRunsOnSubFrames(False)
        profile.scripts().insert(script)
        _PROFILE = profile
        setup_profile_privacy(profile)
    return _PROFILE


def log_exception(exc_type, exc, tb):
    """Ошибки пишутся в ~/.surf/error.log (в .exe без консоли stderr нет)."""
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        with open(DATA_DIR / "error.log", "a", encoding="utf-8") as f:
            traceback.print_exception(exc_type, exc, tb, file=f)
    except Exception:
        pass
    if sys.stderr:
        traceback.print_exception(exc_type, exc, tb)


LANGS = [
    ("ru", "Русский"), ("en", "English"), ("uk", "Українська"), ("de", "Deutsch"),
    ("fr", "Français"), ("es", "Español"), ("it", "Italiano"), ("pl", "Polski"),
    ("tr", "Türkçe"), ("zh-CN", "中文"), ("ja", "日本語"), ("ko", "한국어"),
]
LANG_NAMES = dict(LANGS)
TRANSLATE_SUFFIX = ".translate.goog"


def translate_url(url, lang):
    """Адрес переведённой версии страницы (сайт-прокси Google Translate)."""
    try:
        u = urlparse(url)
    except ValueError:
        return None
    host = u.hostname or ""
    if u.scheme not in ("http", "https") or "." not in host:
        return None
    if host.endswith(TRANSLATE_SUFFIX) or re.fullmatch(r"[\d.]+", host):
        return None
    if u.port not in (None, 80, 443):
        return None
    new_host = host.replace("-", "--").replace(".", "-") + TRANSLATE_SUFFIX
    extra = urlencode({"_x_tr_sl": "auto", "_x_tr_tl": lang, "_x_tr_hl": lang, "_x_tr_pto": "wapp"})
    query = (u.query + "&" if u.query else "") + extra
    return urlunparse(("https", new_host, u.path or "/", u.params, query, u.fragment))


def original_url(url):
    """Если страница переведена — вернуть адрес оригинала, иначе None."""
    try:
        u = urlparse(url)
    except ValueError:
        return None
    host = u.hostname or ""
    if not host.endswith(TRANSLATE_SUFFIX):
        return None
    base = host[: -len(TRANSLATE_SUFFIX)]
    orig_host = base.replace("--", "\x00").replace("-", ".").replace("\x00", "-")
    pairs = [(k, v) for k, v in parse_qsl(u.query, keep_blank_values=True)
             if not k.startswith("_x_tr_")]
    return urlunparse(("https", orig_host, u.path, u.params, urlencode(pairs), u.fragment))


def version_tuple(v):
    return tuple(int(x) for x in re.findall(r"\d+", str(v))) or (0,)


def format_size(n):
    n = float(max(n, 0))
    for unit in ("Б", "КБ", "МБ", "ГБ"):
        if n < 1024 or unit == "ГБ":
            return ("%d %s" % (n, unit)) if unit == "Б" else ("%.1f %s" % (n, unit))
        n /= 1024


def default_download_dir():
    path = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation)
    return path or str(Path.home() / "Downloads")


def unique_name(folder, name):
    """Если файл уже есть — добавить (1), (2)... чтобы ничего не перезаписать."""
    name = Path(name).name or "download"
    stem, suffix = Path(name).stem, Path(name).suffix
    candidate, i = name, 1
    while (Path(folder) / candidate).exists():
        candidate = "%s (%d)%s" % (stem, i, suffix)
        i += 1
    return candidate


# ---------- Режим ИИ и голосовой ввод ----------
PROVIDERS = {
    "groq": {
        "name": "Groq (бесплатно)",
        "base": "https://api.groq.com/openai/v1",
        "model": "llama-3.3-70b-versatile",
        "keys_url": "https://console.groq.com/keys",
        "hint": "Бесплатно, регистрация без карты. Этот же ключ работает и для голосового ввода.",
    },
    "openrouter": {
        "name": "OpenRouter (бесплатные модели)",
        "base": "https://openrouter.ai/api/v1",
        "model": "meta-llama/llama-3.3-70b-instruct:free",
        "keys_url": "https://openrouter.ai/keys",
        "hint": "Берите модели с пометкой :free. Для голоса нужен отдельный ключ Groq (ниже).",
    },
    "gemini": {
        "name": "Google Gemini (бесплатно)",
        "base": "https://generativelanguage.googleapis.com/v1beta/openai",
        "model": "gemini-2.0-flash",
        "keys_url": "https://aistudio.google.com/apikey",
        "hint": "Бесплатно в Google AI Studio. Для голоса нужен отдельный ключ Groq (ниже).",
    },
    "custom": {
        "name": "Свой сервис (OpenAI-совместимый)",
        "base": "",
        "model": "",
        "keys_url": "",
        "hint": "Любой сервис с OpenAI-совместимым API: укажите адрес (…/v1) и модель.",
    },
}
PROVIDER_ORDER = ["groq", "openrouter", "gemini", "custom"]
VOICE_BASE = "https://api.groq.com/openai/v1"
VOICE_MODEL = "whisper-large-v3-turbo"
VOICE_LANGS = [("", "Авто"), ("ru", "Русский"), ("en", "English"), ("uk", "Українська"),
               ("de", "Deutsch"), ("fr", "Français"), ("es", "Español")]

AI_SYSTEM_PROMPT = (
    "Ты помощник, встроенный в браузер surf. Отвечай на языке пользователя "
    "(по умолчанию по-русски), кратко и по делу. Используй markdown: списки, "
    "**жирный текст**, блоки кода. Если дан текст страницы, опирайся на него "
    "и не выдумывай фактов, которых там нет."
)
PAGE_CONTEXT_CHARS = 9000


def ai_config(settings):
    prov = settings.get("ai_provider", "groq")
    if prov not in PROVIDERS:
        prov = "groq"
    info = PROVIDERS[prov]
    base = settings.get("ai_base_url", "") if prov == "custom" else info["base"]
    keys = settings.get("ai_keys") or {}
    models = settings.get("ai_models") or {}
    return {
        "provider": prov,
        "base": (base or "").strip().rstrip("/"),
        "key": (keys.get(prov) or "").strip(),
        "model": (models.get(prov) or info["model"] or "").strip(),
    }


def voice_config(settings):
    key = (settings.get("voice_key") or "").strip()
    if not key and settings.get("ai_provider", "groq") == "groq":
        key = ((settings.get("ai_keys") or {}).get("groq") or "").strip()
    return {"key": key, "base": VOICE_BASE, "model": VOICE_MODEL,
            "lang": settings.get("voice_lang", "")}


def api_error_text(status, body):
    """Понятное сообщение об ошибке API по коду ответа и телу."""
    detail = ""
    try:
        data = json.loads(bytes(body).decode("utf-8", "ignore"))
        if isinstance(data, list) and data:
            data = data[0]
        err = data.get("error", data) if isinstance(data, dict) else {}
        detail = err.get("message", "") if isinstance(err, dict) else str(err)
    except Exception:  # noqa: BLE001
        pass
    detail = (detail or "").strip()[:200]
    if status in (401, 403):
        msg = "Ключ не подошёл (неверный или без доступа). Проверьте API-ключ в настройках."
    elif status == 404:
        msg = ("Модель или адрес не найдены. Проверьте модель в настройках "
               "(кнопка «Проверить ключ» обновит список моделей).")
    elif status == 429:
        msg = "Достигнут лимит бесплатного плана. Подождите минуту или выберите другую модель."
    elif status == 413:
        msg = "Запрос слишком длинный для бесплатного плана."
    elif status:
        msg = "Ошибка сервера (%d)." % status
    else:
        msg = ""
    return (msg + (" " + detail if detail else "")).strip()


MULTIMEDIA_HELP = (
    "В этой сборке surf нет поддержки микрофона. Один раз пересоберите браузер: "
    "запустите build.bat, затем install.bat (в новом build.bat это уже учтено)."
)


def normalize_url(text):
    text = text.strip()
    if not text:
        return ""
    if not text.startswith(("http://", "https://")):
        text = "https://" + text
    host = urlparse(text).netloc
    if not host or ("." not in host and host != "localhost"):
        return ""
    return text


# ---------- Стартовая страница surf ----------
START_HTML = """
<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="utf-8">
<title>Новая вкладка</title>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  html { background: #060d1b; }
  body {
    min-height: 100vh; padding: 40px 0 200px;
    font-family: "Segoe UI", "Helvetica Neue", Arial, sans-serif;
    color: #e6f1ff;
    background: radial-gradient(1200px 700px at 50% -10%, #12406b 0%, #0a1a33 45%, #060d1b 100%) fixed;
    display: flex; flex-direction: column; align-items: center;
    justify-content: center; overflow-x: hidden;
  }
  /* Зимняя тема: мягкий серый фон (не слепит), тёмный текст, без волн */
  html.winter { background: #c9ced5; }
  body.winter {
    background: radial-gradient(1100px 650px at 50% -10%, #e2e5e9 0%, #cfd4da 55%, #bcc3cb 100%) fixed;
    color: #1f2937;
  }
  body.winter .greet { color: #4b6584; }
  body.winter .logo {
    background: linear-gradient(135deg, #2f7ea6 0%, #3f66a8 50%, #5a58a8 100%);
    -webkit-background-clip: text; background-clip: text; color: transparent;
    filter: drop-shadow(0 6px 18px rgba(40,60,100,.18));
  }
  body.winter .tag { color: #5b6573; }
  body.winter .search { color: #1f2937; background: #e8ebef; border-color: #b3bac3; }
  body.winter .search::placeholder { color: #7b8592; }
  body.winter .search:focus {
    background: #f1f3f5; border-color: #5b7fb0;
    box-shadow: 0 0 0 4px rgba(91,127,176,.2), 0 10px 30px rgba(91,127,176,.18);
  }
  body.winter .tile:hover { background: rgba(31,41,55,.07); }
  body.winter .icon { background: #e8ebef; border-color: #b3bac3; box-shadow: 0 4px 14px rgba(31,41,55,.15); }
  body.winter .tile:hover .icon { border-color: #5b7fb0; }
  body.winter .letter { color: #3f66a8; }
  body.winter .plus { color: #4b5563; }
  body.winter .label { color: #374151; }
  body.winter .tools button { background: #d5dae0; color: #374151; }
  body.winter .tools button:hover { background: #5b7fb0; color: #ffffff; }
  body.winter .tools button.del:hover { background: #ef4444; color: #ffffff; }
  body.winter .waves-wrap { display: none; }
  body.winter .overlay { background: rgba(31,41,55,.4); }
  body.winter .dialog { background: #e8ebef; border-color: #b3bac3; box-shadow: 0 20px 60px rgba(31,41,55,.3); }
  body.winter .dialog h2 { color: #1f2937; }
  body.winter .dialog label { color: #5b6573; }
  body.winter .dialog input { background: #f1f3f5; border-color: #b3bac3; color: #1f2937; }
  body.winter .dialog input:focus { border-color: #5b7fb0; }
  body.winter .btn.cancel { color: #5b6573; }
  body.winter .btn.cancel:hover { background: rgba(31,41,55,.08); }

  /* Деревья без листвы (только в зимней теме) */
  #trees { position: fixed; top: 0; left: 0; width: 100%; height: 100%;
           pointer-events: none; z-index: 1; display: none; }
  body.winter #trees { display: block; }
  #trees svg { position: absolute; bottom: 0; overflow: visible; }
  #treeL { left: -1vw; width: 20vw; max-width: 300px; height: 48vh; }
  #treeR { right: -1vw; width: 17vw; max-width: 260px; height: 40vh; }

  .greet { font-size: 14px; letter-spacing: 3px; text-transform: uppercase;
           color: #7dd3fc; opacity: .8; margin-bottom: 4px; z-index: 2; }
  .logo {
    font-size: 104px; font-weight: 800; letter-spacing: -4px; line-height: 1; z-index: 2;
    background: linear-gradient(135deg, #67e8f9 0%, #38bdf8 40%, #818cf8 100%);
    -webkit-background-clip: text; background-clip: text; color: transparent;
    filter: drop-shadow(0 8px 40px rgba(56,189,248,.35));
  }
  .tag { margin: 6px 0 28px; color: #8fb3d9; font-size: 15px; z-index: 2; }

  form { width: min(640px, 86vw); position: relative; z-index: 2; }
  .search {
    width: 100%; padding: 17px 26px; font-size: 17px; color: #fff;
    background: rgba(255,255,255,.07); border: 1px solid rgba(125,211,252,.25);
    border-radius: 999px; outline: none; backdrop-filter: blur(10px); transition: all .25s;
  }
  .search::placeholder { color: #7f9cc0; }
  .searchwrap { position: relative; }
  .searchwrap .search { padding-right: 160px; }
  .sbtns { position: absolute; right: 10px; top: 50%; transform: translateY(-50%); display: flex; gap: 6px; }
  .sbtn { border: none; cursor: pointer; border-radius: 999px; background: rgba(255,255,255,.1);
          color: #e6f1ff; padding: 8px 12px; font-size: 14px; }
  .sbtn.ai { background: linear-gradient(135deg, #38bdf8, #6366f1); color: #fff; font-weight: 600; }
  .sbtn:hover { filter: brightness(1.2); }
  body.winter .sbtn { background: #d5dae0; color: #1f2937; }
  body.winter .sbtn.ai { background: linear-gradient(135deg, #2f7ea6, #5a58a8); color: #fff; }
  .search:focus {
    border-color: #38bdf8; background: rgba(255,255,255,.1);
    box-shadow: 0 0 0 4px rgba(56,189,248,.18), 0 10px 40px rgba(56,189,248,.25);
  }

  /* Ярлыки */
  .shortcuts {
    display: flex; flex-wrap: wrap; justify-content: center;
    gap: 6px 10px; max-width: 920px; margin-top: 36px; z-index: 2;
  }
  .tile {
    position: relative; width: 112px; padding: 12px 6px 10px;
    display: flex; flex-direction: column; align-items: center;
    border-radius: 16px; transition: background .2s;
  }
  .tile:hover { background: rgba(255,255,255,.07); }
  .icon {
    width: 64px; height: 64px; border-radius: 50%; cursor: pointer;
    background: rgba(8,18,38,.8); border: 1px solid rgba(125,211,252,.18);
    display: flex; align-items: center; justify-content: center; text-decoration: none;
    box-shadow: 0 6px 18px rgba(0,0,0,.35); transition: transform .2s, border-color .2s;
  }
  .tile:hover .icon { transform: translateY(-3px); border-color: rgba(56,189,248,.6); }
  .icon img { width: 32px; height: 32px; border-radius: 6px; }
  .letter { font-size: 26px; font-weight: 700; color: #67e8f9; }
  .plus { font-size: 34px; font-weight: 300; color: #cfe8ff; line-height: 1; }
  .label {
    margin-top: 10px; font-size: 13px; color: #cfe8ff; max-width: 102px; text-align: center;
    overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
  }
  .tools { position: absolute; top: 6px; right: 6px; display: none; gap: 3px; }
  .tile:hover .tools { display: flex; }
  .tools button {
    width: 22px; height: 22px; border-radius: 50%; border: none; cursor: pointer;
    background: rgba(20,40,80,.95); color: #cfe8ff; font-size: 12px; line-height: 22px;
  }
  .tools button:hover { background: #38bdf8; color: #04121f; }
  .tools button.del:hover { background: #ef4444; color: #fff; }

  /* Окно добавления */
  .overlay {
    position: fixed; inset: 0; display: none; align-items: center; justify-content: center;
    background: rgba(3,8,20,.65); backdrop-filter: blur(6px); z-index: 10;
  }
  .overlay.show { display: flex; }
  .dialog {
    width: 380px; padding: 26px; border-radius: 20px;
    background: #0e1f3f; border: 1px solid rgba(125,211,252,.25);
    box-shadow: 0 20px 60px rgba(0,0,0,.5);
  }
  .dialog h2 { font-size: 20px; margin-bottom: 18px; color: #fff; }
  .dialog label { display: block; font-size: 12px; color: #8fb3d9; margin: 12px 0 6px; }
  .dialog input {
    width: 100%; padding: 12px 14px; font-size: 15px; color: #fff; outline: none;
    background: #12254a; border: 1px solid #1c3563; border-radius: 12px;
  }
  .dialog input:focus { border-color: #38bdf8; }
  .actions { display: flex; justify-content: flex-end; gap: 10px; margin-top: 22px; }
  .btn { padding: 10px 20px; border: none; border-radius: 12px; font-size: 14px; cursor: pointer; }
  .btn.cancel { background: transparent; color: #8fb3d9; }
  .btn.cancel:hover { background: rgba(255,255,255,.07); }
  .btn.save { background: linear-gradient(135deg, #38bdf8, #6366f1); color: #fff; font-weight: 600; }
  .btn.save:hover { filter: brightness(1.12); }
  .error { color: #f87171; font-size: 12px; margin-top: 10px; min-height: 14px; }

  /* Волны */
  .waves-wrap { position: fixed; left: 0; bottom: 0; width: 100%; height: 200px;
                overflow: hidden; pointer-events: none; z-index: 0; }
  .waves-wrap svg { position: absolute; bottom: 0; left: 0; width: 200%; height: 100%; }
  .w1 { animation: move 14s linear infinite; opacity: .35; }
  .w2 { animation: move 22s linear infinite reverse; opacity: .25; }
  @keyframes move { from { transform: translateX(0); } to { transform: translateX(-50%); } }

  /* Часы и фон */
  .clock { z-index: 2; text-align: center; margin-bottom: 14px; }
  .clock .time { font-size: 68px; font-weight: 300; letter-spacing: -2px; line-height: 1; color: #eaf4ff; }
  .clock .date { margin-top: 6px; font-size: 14px; color: #8fb3d9; }
  body.winter .clock .time { color: #1f2937; }
  body.winter .clock .date { color: #5b6573; }
  #bgwrap { position: fixed; inset: 0; z-index: -2; overflow: hidden; background: #000; }
  #bgwrap canvas, #bgwrap img, #bgwrap video { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; }
  #dim { position: fixed; inset: 0; z-index: -1; background: #000; opacity: 0; pointer-events: none; transition: opacity .3s; }
  #bghint { position: fixed; left: 50%; bottom: 24px; transform: translateX(-50%); display: none; z-index: 6;
            background: rgba(0,0,0,.72); color: #fff; padding: 10px 16px; border-radius: 12px; font-size: 13px;
            max-width: 80vw; text-align: center; }
  html.hasbg, body.hasbg { background: transparent !important; }
  body.hasbg .waves-wrap { display: none; }
  body.hasbg .search { background: rgba(8,18,38,.58); border-color: rgba(255,255,255,.25); }
  body.hasbg .search::placeholder { color: #d5e6ff; }
  body.hasbg .greet, body.hasbg .tag, body.hasbg .label, body.hasbg .clock .date {
    color: #f1f7ff; text-shadow: 0 1px 8px rgba(0,0,0,.65); }
  body.hasbg .clock .time { color: #ffffff; text-shadow: 0 2px 16px rgba(0,0,0,.5); }
  /* Режим ИИ в строке поиска */
  .aiicon { position: absolute; left: 22px; top: 50%; transform: translateY(-50%); display: none; font-size: 20px; z-index: 3; }
  .searchwrap.ai-on .aiicon { display: block; }
  .searchwrap.ai-on .search { padding-left: 56px; padding-right: 210px; border: 2px solid transparent;
    background: linear-gradient(rgba(9,20,42,.92), rgba(9,20,42,.92)) padding-box,
                linear-gradient(135deg, #38bdf8, #818cf8, #c084fc) border-box;
    box-shadow: 0 0 0 4px rgba(129,140,248,.16), 0 12px 44px rgba(99,102,241,.4); }
  .sbtn.ai.on { background: linear-gradient(135deg, #38bdf8, #8b5cf6); box-shadow: 0 0 14px rgba(139,92,246,.6); }
  body.winter .searchwrap.ai-on .search {
    background: linear-gradient(#f1f3f5, #f1f3f5) padding-box,
                linear-gradient(135deg, #2f7ea6, #5a58a8, #8b5cf6) border-box; }
  /* Снег */
  #snow { position: fixed; top: 0; left: 0; width: 100%; height: 100%;
          pointer-events: none; z-index: 5; display: none; }
</style>
</head>
<body>
  <div id="bgwrap"></div><div id="dim"></div><div id="bghint"></div>
  <div class="clock"><div class="time" id="time"></div><div class="date" id="date"></div></div>
  <div class="greet" id="greet">welcome</div>
  <div class="logo">surf</div>
  <div class="tag">ловите волну интернета</div>

  <form action="https://www.google.com/search" method="get">
    <div class="searchwrap" id="swrap">
      <span class="aiicon">✨</span>
      <input class="search" id="q" name="q" placeholder="Искать в интернете..." autofocus autocomplete="off">
      <div class="sbtns">
        <button type="button" class="sbtn" id="micBtn" title="Голосовой поиск">🎤</button>
        <button type="button" class="sbtn ai" id="aiBtn" title="Режим ИИ">✨ ИИ</button>
      </div>
    </div>
  </form>

  <div class="shortcuts" id="shortcuts"></div>

  <div class="overlay" id="overlay">
    <div class="dialog">
      <h2 id="dlgTitle">Новый ярлык</h2>
      <label>Название</label>
      <input id="fName" placeholder="Например, Почта" autocomplete="off">
      <label>Адрес сайта</label>
      <input id="fUrl" placeholder="example.com" autocomplete="off">
      <div class="error" id="err"></div>
      <div class="actions">
        <button class="btn cancel" id="btnCancel">Отмена</button>
        <button class="btn save" id="btnSave">Готово</button>
      </div>
    </div>
  </div>

  <div class="waves-wrap">
    <svg class="w1" viewBox="0 0 2400 200" preserveAspectRatio="none">
      <path fill="#38bdf8" d="M0,110 Q150,50 300,110 T600,110 T900,110 T1200,110 T1500,110 T1800,110 T2100,110 T2400,110 L2400,200 L0,200 Z"/>
    </svg>
    <svg class="w2" viewBox="0 0 2400 200" preserveAspectRatio="none">
      <path fill="#6366f1" d="M0,140 Q150,90 300,140 T600,140 T900,140 T1200,140 T1500,140 T1800,140 T2100,140 T2400,140 L2400,200 L0,200 Z"/>
    </svg>
  </div>

  <div id="trees">
    <svg id="treeL" viewBox="0 0 400 560" preserveAspectRatio="xMidYMax meet"></svg>
    <svg id="treeR" viewBox="0 0 400 560" preserveAspectRatio="xMidYMax meet"></svg>
  </div>

  <canvas id="snow"></canvas>

<script>
  var SHORTCUTS = __SHORTCUTS__;
  var WINTER = __WINTER__;
  var ENGINE = "__ENGINE__";
  var TZ = __TZ__;
  var HOUR12 = __HOUR12__;
  var BG = __BG__;
  var AIMODE = __AIMODE__;
  var editIndex = -1;

  var h = new Date().getHours();
  document.getElementById("greet").textContent =
    h < 6 ? "доброй ночи" : h < 12 ? "доброе утро" : h < 18 ? "добрый день" : "добрый вечер";

  function hostOf(url) {
    try { return new URL(url).hostname; } catch (e) { return ""; }
  }

  function makeTile(s, i) {
    var tile = document.createElement("div");
    tile.className = "tile";

    var a = document.createElement("a");
    a.className = "icon";
    a.href = s.url;

    var letter = document.createElement("span");
    letter.className = "letter";
    letter.textContent = (s.name || "?").charAt(0).toUpperCase();

    var img = document.createElement("img");
    img.src = "https://www.google.com/s2/favicons?sz=64&domain=" + hostOf(s.url);
    img.onerror = function () { img.remove(); a.appendChild(letter); };
    a.appendChild(img);
    tile.appendChild(a);

    var label = document.createElement("div");
    label.className = "label";
    label.textContent = s.name;
    tile.appendChild(label);

    var tools = document.createElement("div");
    tools.className = "tools";
    var edit = document.createElement("button");
    edit.textContent = "✎"; edit.title = "Изменить";
    edit.onclick = function () { openDialog(i); };
    var del = document.createElement("button");
    del.className = "del"; del.textContent = "✕"; del.title = "Удалить";
    del.onclick = function () { location.href = "surf://delete?i=" + i; };
    tools.appendChild(edit); tools.appendChild(del);
    tile.appendChild(tools);
    return tile;
  }

  function render() {
    var box = document.getElementById("shortcuts");
    box.innerHTML = "";
    SHORTCUTS.forEach(function (s, i) { box.appendChild(makeTile(s, i)); });

    var add = document.createElement("div");
    add.className = "tile";
    var ic = document.createElement("div");
    ic.className = "icon";
    ic.innerHTML = '<span class="plus">+</span>';
    ic.onclick = function () { openDialog(-1); };
    var lb = document.createElement("div");
    lb.className = "label";
    lb.textContent = "Новый ярлык";
    add.appendChild(ic); add.appendChild(lb);
    box.appendChild(add);
  }

  var overlay = document.getElementById("overlay");
  var fName = document.getElementById("fName");
  var fUrl = document.getElementById("fUrl");
  var err = document.getElementById("err");

  function openDialog(i) {
    editIndex = i;
    err.textContent = "";
    document.getElementById("dlgTitle").textContent = i >= 0 ? "Изменить ярлык" : "Новый ярлык";
    fName.value = i >= 0 ? SHORTCUTS[i].name : "";
    fUrl.value = i >= 0 ? SHORTCUTS[i].url : "";
    overlay.classList.add("show");
    setTimeout(function () { (i >= 0 ? fName : fUrl).focus(); }, 30);
  }
  function closeDialog() { overlay.classList.remove("show"); }

  function saveDialog() {
    var url = fUrl.value.trim();
    if (!url) { err.textContent = "Введите адрес сайта"; return; }
    var action = editIndex >= 0 ? "edit" : "add";
    location.href = "surf://" + action + "?i=" + editIndex +
      "&name=" + encodeURIComponent(fName.value.trim()) +
      "&url=" + encodeURIComponent(url);
  }

  document.getElementById("btnCancel").onclick = closeDialog;
  document.getElementById("btnSave").onclick = saveDialog;
  overlay.addEventListener("mousedown", function (e) { if (e.target === overlay) closeDialog(); });
  document.addEventListener("keydown", function (e) {
    if (!overlay.classList.contains("show")) return;
    if (e.key === "Escape") closeDialog();
    if (e.key === "Enter") saveDialog();
  });

  /* ---------- Снегопад (зимняя тема) ---------- */
  var canvas = document.getElementById("snow");
  var ctx = canvas.getContext("2d");
  var flakes = [];
  var snowing = false;
  var W = 0, H = 0;

  function resizeSnow() {
    var dpr = window.devicePixelRatio || 1;
    W = window.innerWidth; H = window.innerHeight;
    canvas.width = W * dpr; canvas.height = H * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }

  function makeFlake(randomY) {
    var r = Math.random() * 3 + 1;
    return {
      x: Math.random() * W,
      y: randomY ? Math.random() * H : -10,
      r: r,
      v: r * 0.35 + 0.4,
      a: Math.random() * Math.PI * 2,
      s: Math.random() * 0.02 + 0.005,
      o: 0.4 + Math.random() * 0.5
    };
  }

  function seedFlakes() {
    flakes = [];
    for (var i = 0; i < 140; i++) flakes.push(makeFlake(true));
  }

  function snowFrame() {
    if (!snowing) return;
    // Если размер окна изменился (или страница только что загрузилась) — пересчитать снег
    if (W !== window.innerWidth || H !== window.innerHeight) {
      resizeSnow();
      seedFlakes();
    }
    ctx.clearRect(0, 0, W, H);
    for (var i = 0; i < flakes.length; i++) {
      var f = flakes[i];
      f.a += f.s;
      f.x += Math.sin(f.a) * 0.6 + 0.15;
      f.y += f.v;
      if (f.y > H + 10 || f.x > W + 10) { flakes[i] = makeFlake(false); f = flakes[i]; }
      ctx.beginPath();
      ctx.arc(f.x, f.y, f.r, 0, Math.PI * 2);
      ctx.fillStyle = "rgba(255,255,255," + Math.min(1, f.o + 0.2) + ")";
      ctx.fill();
      ctx.strokeStyle = "rgba(120,135,155,0.35)";
      ctx.lineWidth = 0.8;
      ctx.stroke();
    }
    requestAnimationFrame(snowFrame);
  }

  /* ---------- Деревья без листвы ---------- */
  var treesBuilt = false;

  function seeded(seed) {
    return function () {
      seed = (seed * 16807) % 2147483647;
      return (seed - 1) / 2147483646;
    };
  }

  function branch(svg, x, y, angle, len, w, depth, rand) {
    if (depth <= 0 || len < 6) return;
    var x2 = x + Math.sin(angle) * len;
    var y2 = y - Math.cos(angle) * len;
    var line = document.createElementNS("http://www.w3.org/2000/svg", "line");
    line.setAttribute("x1", x); line.setAttribute("y1", y);
    line.setAttribute("x2", x2); line.setAttribute("y2", y2);
    line.setAttribute("stroke", "#4b3f38");
    line.setAttribute("stroke-width", w);
    line.setAttribute("stroke-linecap", "round");
    svg.appendChild(line);

    var n = (depth > 2 && rand() < 0.3) ? 3 : 2;
    for (var k = 0; k < n; k++) {
      var a = angle + (k - (n - 1) / 2) * 0.5 + (rand() - 0.5) * 0.35;
      branch(svg, x2, y2, a, len * (0.68 + rand() * 0.12), Math.max(w * 0.7, 0.8), depth - 1, rand);
    }
  }

  function buildTrees() {
    if (treesBuilt) return;
    treesBuilt = true;
    var ns = "http://www.w3.org/2000/svg";
    [["treeL", 7, 118, 0.12], ["treeR", 31, 108, -0.1]].forEach(function (cfg) {
      var svg = document.getElementById(cfg[0]);
      var ground = document.createElementNS(ns, "ellipse");
      ground.setAttribute("cx", 200); ground.setAttribute("cy", 560);
      ground.setAttribute("rx", 170); ground.setAttribute("ry", 14);
      ground.setAttribute("fill", "#eceff3");
      svg.appendChild(ground);
      branch(svg, 200, 556, cfg[3], cfg[2], 13, 9, seeded(cfg[1]));
    });
  }

  function setWinter(on) {
    WINTER = !!on;
    applyTheme();
    if (on) buildTrees();
    if (on) {
      if (snowing) return;
      resizeSnow();
      seedFlakes();
      canvas.style.display = "block";
      snowing = true;
      requestAnimationFrame(snowFrame);
    } else {
      snowing = false;
      canvas.style.display = "none";
      ctx.clearRect(0, 0, W, H);
    }
  }
  window.addEventListener("resize", function () { if (snowing) { resizeSnow(); seedFlakes(); } });

  function setEngine(e) { ENGINE = e; }
  /* ---------- Часы ---------- */
  var elTime = document.getElementById("time"), elDate = document.getElementById("date");
  function tick() {
    var d = new Date();
    var to = { hour: "2-digit", minute: "2-digit", hour12: HOUR12 };
    var dto = { weekday: "long", day: "numeric", month: "long" };
    if (TZ) { to.timeZone = TZ; dto.timeZone = TZ; }
    var hour = d.getHours();
    try {
      elTime.textContent = new Intl.DateTimeFormat("ru-RU", to).format(d);
      var ds = new Intl.DateTimeFormat("ru-RU", dto).format(d);
      elDate.textContent = ds.charAt(0).toUpperCase() + ds.slice(1);
      var ho = { hour: "numeric", hourCycle: "h23" };
      if (TZ) ho.timeZone = TZ;
      hour = parseInt(new Intl.DateTimeFormat("en-GB", ho).format(d), 10);
    } catch (e) { TZ = ""; }
    document.getElementById("greet").textContent =
      hour < 6 ? "доброй ночи" : hour < 12 ? "доброе утро" : hour < 18 ? "добрый день" : "добрый вечер";
  }
  function setClock(tz, h12) { TZ = tz; HOUR12 = !!h12; tick(); }
  setInterval(tick, 1000);
  tick();

  /* ---------- Режим ИИ в строке поиска ---------- */
  var swrap = document.getElementById("swrap"), qInput = document.getElementById("q");
  var aiBtn = document.getElementById("aiBtn"), micBtn = document.getElementById("micBtn");
  function setAiMode(on, notify) {
    AIMODE = !!on;
    swrap.classList.toggle("ai-on", AIMODE);
    aiBtn.classList.toggle("on", AIMODE);
    aiBtn.textContent = AIMODE ? "Режим ИИ ✕" : "✨ ИИ";
    qInput.placeholder = AIMODE ? "Задайте вопрос…" : "Искать в интернете...";
    if (notify) location.href = "surf://aimode?on=" + (AIMODE ? 1 : 0) + "&t=" + Date.now();
  }
  aiBtn.onclick = function () { setAiMode(!AIMODE, true); qInput.focus(); };
  micBtn.onclick = function () {
    location.href = "surf://voice?target=" + (AIMODE ? "ai" : "search") + "&t=" + Date.now();
  };
  document.querySelector("form").addEventListener("submit", function (e) {
    var v = qInput.value.trim();
    if (AIMODE) {
      e.preventDefault();
      if (v) { location.href = "surf://ai?q=" + encodeURIComponent(v) + "&t=" + Date.now(); qInput.value = ""; }
      return;
    }
    if (ENGINE !== "surf") return;
    e.preventDefault();
    if (v) location.href = "surf://search?q=" + encodeURIComponent(v) + "&t=" + Date.now();
  });
  setAiMode(AIMODE, false);

  /* ---------- Фоны ---------- */
  var bgWrap = document.getElementById("bgwrap"), dimEl = document.getElementById("dim");
  var bgHint = document.getElementById("bghint");
  var sceneStop = null;
  function hasBg() { return !!(BG && BG.type && BG.type !== "none"); }
  function applyTheme() {
    var w = !!WINTER && !hasBg();
    document.body.classList.toggle("winter", w);
    document.documentElement.classList.toggle("winter", w);
  }
  function rnd(a, b) { return a + Math.random() * (b - a); }
  function skyGrad(ctx, H, stops) {
    var g = ctx.createLinearGradient(0, 0, 0, H);
    stops.forEach(function (s) { g.addColorStop(s[0], s[1]); });
    return g;
  }
  function ridge(ctx, W, H, base, amp, freq, seed, color) {
    ctx.fillStyle = color; ctx.beginPath(); ctx.moveTo(0, H);
    for (var x = 0; x <= W; x += 4) {
      var n = Math.sin(x * freq + seed) * 0.5 + Math.sin(x * freq * 2.3 + seed * 2.1) * 0.3 + Math.sin(x * freq * 5.1 + seed * 3.7) * 0.2;
      ctx.lineTo(x, H * base - n * H * amp);
    }
    ctx.lineTo(W, H); ctx.closePath(); ctx.fill();
  }
  var SCENES = {
    aurora: function () {
      var stars = [], i;
      for (i = 0; i < 140; i++) stars.push([Math.random(), Math.random() * 0.75, rnd(0.6, 1.6), rnd(0, 6)]);
      var cols = ["80,255,170", "70,210,255", "170,120,255", "100,255,210"];
      return function (ctx, W, H, t) {
        ctx.fillStyle = skyGrad(ctx, H, [[0, "#020617"], [0.6, "#0a1c3a"], [1, "#0f2a2e"]]); ctx.fillRect(0, 0, W, H);
        stars.forEach(function (s) {
          ctx.fillStyle = "rgba(255,255,255," + (0.25 + 0.6 * Math.abs(Math.sin(t * 0.9 + s[3]))) + ")";
          ctx.fillRect(s[0] * W, s[1] * H, s[2], s[2]);
        });
        ctx.globalCompositeOperation = "lighter";
        for (var k = 0; k < 4; k++) {
          var base = H * (0.26 + k * 0.06), x, y;
          var g = ctx.createLinearGradient(0, base - H * 0.12, 0, base + H * 0.34);
          g.addColorStop(0, "rgba(" + cols[k] + ",0)"); g.addColorStop(0.35, "rgba(" + cols[k] + ",0.34)"); g.addColorStop(1, "rgba(" + cols[k] + ",0)");
          ctx.fillStyle = g; ctx.beginPath();
          for (x = 0; x <= W; x += 4) {
            y = base + Math.sin(x * 0.012 + t * 0.45 + k * 1.7) * H * 0.06 + Math.sin(x * 0.031 - t * 0.3 + k) * H * 0.022;
            if (x === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
          }
          for (x = W; x >= 0; x -= 4) {
            y = base + H * (0.2 + 0.07 * Math.sin(x * 0.02 + t * 0.4 + k)) + Math.sin(x * 0.012 + t * 0.45 + k * 1.7) * H * 0.05;
            ctx.lineTo(x, y);
          }
          ctx.closePath(); ctx.fill();
        }
        ctx.globalCompositeOperation = "source-over";
        ridge(ctx, W, H, 0.9, 0.16, 0.006, 1.3, "#040f19");
      };
    },
    sunset: function () {
      return function (ctx, W, H, t) {
        var hz = H * 0.6, i, x;
        ctx.fillStyle = skyGrad(ctx, hz, [[0, "#1e1b4b"], [0.35, "#7e22ce"], [0.7, "#f97316"], [1, "#fde68a"]]);
        ctx.fillRect(0, 0, W, hz);
        var sx = W * 0.5, sr = H * 0.075, sy = hz - sr * 0.15;
        var glow = ctx.createRadialGradient(sx, sy, sr * 0.5, sx, sy, sr * 6);
        glow.addColorStop(0, "rgba(255,220,150,.75)"); glow.addColorStop(1, "rgba(255,150,60,0)");
        ctx.fillStyle = glow; ctx.fillRect(0, 0, W, hz);
        ctx.fillStyle = "#fff4c2"; ctx.beginPath(); ctx.arc(sx, sy, sr, 0, 6.283); ctx.fill();
        for (i = 0; i < 5; i++) {
          var cx = ((i * 0.27 + t * 0.006) % 1.3 - 0.15) * W, cy = H * (0.12 + i * 0.07);
          ctx.fillStyle = "rgba(255,170,110," + (0.18 + i * 0.03) + ")";
          ctx.beginPath(); ctx.ellipse(cx, cy, W * 0.16, H * 0.018, 0, 0, 6.283); ctx.fill();
        }
        var og = ctx.createLinearGradient(0, hz, 0, H);
        og.addColorStop(0, "#b45309"); og.addColorStop(0.25, "#7c2d12"); og.addColorStop(1, "#1e1b4b");
        ctx.fillStyle = og; ctx.fillRect(0, hz, W, H - hz);
        for (i = 0; i < 34; i++) {
          var y = hz + Math.pow(i / 34, 1.6) * (H - hz);
          var w = sr * (0.8 + i * 0.16) * (0.55 + 0.45 * Math.sin(t * 1.4 + i * 1.3));
          ctx.fillStyle = "rgba(255,225,160," + (0.55 * (1 - i / 34)) + ")";
          ctx.fillRect(sx - w, y, w * 2, Math.max(1, (H - hz) / 90));
        }
        ctx.strokeStyle = "rgba(255,200,150,.10)"; ctx.lineWidth = 1;
        for (i = 0; i < 14; i++) {
          var wy = hz + (i + 1) / 14 * (H - hz);
          ctx.beginPath();
          for (x = 0; x <= W; x += 6) {
            var yy = wy + Math.sin(x * 0.03 + t * 1.2 + i) * (1 + i * 0.35);
            if (x === 0) ctx.moveTo(x, yy); else ctx.lineTo(x, yy);
          }
          ctx.stroke();
        }
      };
    },
    mountains: function () {
      var mist = [], i;
      for (i = 0; i < 10; i++) mist.push([Math.random(), rnd(0.42, 0.85), rnd(0.12, 0.3), rnd(0.004, 0.012)]);
      var cols = ["#9db8d6", "#7197bd", "#4d7aa3", "#2f5a82", "#1a3a5c"];
      return function (ctx, W, H, t) {
        ctx.fillStyle = skyGrad(ctx, H, [[0, "#7aa7d8"], [0.55, "#f2d6b8"], [1, "#fbe9cf"]]); ctx.fillRect(0, 0, W, H);
        var sg = ctx.createRadialGradient(W * 0.72, H * 0.38, 0, W * 0.72, H * 0.38, H * 0.5);
        sg.addColorStop(0, "rgba(255,244,214,.9)"); sg.addColorStop(1, "rgba(255,244,214,0)");
        ctx.fillStyle = sg; ctx.fillRect(0, 0, W, H);
        for (var l = 0; l < 5; l++) {
          ridge(ctx, W, H, 0.46 + l * 0.11, 0.17 - l * 0.012, 0.007 + l * 0.003, 1.7 * (l + 1), cols[l]);
          mist.forEach(function (m, idx) {
            if (idx % 5 !== l) return;
            var mx = ((m[0] + t * m[3]) % 1.4 - 0.2) * W, r = W * m[2];
            var mg = ctx.createRadialGradient(mx, H * m[1], 0, mx, H * m[1], r);
            mg.addColorStop(0, "rgba(255,255,255,.35)"); mg.addColorStop(1, "rgba(255,255,255,0)");
            ctx.fillStyle = mg; ctx.fillRect(mx - r, H * m[1] - r, r * 2, r * 2);
          });
        }
      };
    },
    night: function () {
      var stars = [], pines = [], i, shoot = null, next = 3;
      for (i = 0; i < 220; i++) stars.push([Math.random(), Math.random() * 0.8, rnd(0.5, 1.7), rnd(0, 6)]);
      for (i = 0; i < 26; i++) pines.push([Math.random(), rnd(0.07, 0.17)]);
      return function (ctx, W, H, t) {
        ctx.fillStyle = skyGrad(ctx, H, [[0, "#01030b"], [0.6, "#0b1636"], [1, "#16284f"]]); ctx.fillRect(0, 0, W, H);
        stars.forEach(function (s) {
          ctx.fillStyle = "rgba(255,255,255," + (0.2 + 0.7 * Math.abs(Math.sin(t * 0.7 + s[3]))) + ")";
          ctx.fillRect(s[0] * W, s[1] * H, s[2], s[2]);
        });
        var mx = W * 0.8, my = H * 0.22;
        var mg = ctx.createRadialGradient(mx, my, 0, mx, my, H * 0.22);
        mg.addColorStop(0, "rgba(240,244,255,.5)"); mg.addColorStop(1, "rgba(240,244,255,0)");
        ctx.fillStyle = mg; ctx.fillRect(mx - H * 0.22, my - H * 0.22, H * 0.44, H * 0.44);
        ctx.fillStyle = "#f8f4e3"; ctx.beginPath(); ctx.arc(mx, my, H * 0.045, 0, 6.283); ctx.fill();
        if (t > next && !shoot) { shoot = { x: rnd(0.1, 0.7) * W, y: rnd(0.05, 0.3) * H, t0: t }; next = t + rnd(5, 9); }
        if (shoot) {
          var k = (t - shoot.t0) / 0.9;
          if (k > 1) shoot = null;
          else {
            var x0 = shoot.x + k * W * 0.35, y0 = shoot.y + k * H * 0.2;
            var tg = ctx.createLinearGradient(x0, y0, x0 - W * 0.12, y0 - H * 0.07);
            tg.addColorStop(0, "rgba(255,255,255," + (1 - k) + ")"); tg.addColorStop(1, "rgba(255,255,255,0)");
            ctx.strokeStyle = tg; ctx.lineWidth = 1.6; ctx.beginPath(); ctx.moveTo(x0, y0); ctx.lineTo(x0 - W * 0.12, y0 - H * 0.07); ctx.stroke();
          }
        }
        ridge(ctx, W, H, 0.9, 0.05, 0.004, 4.2, "#050b18");
        ctx.fillStyle = "#03070f";
        pines.forEach(function (p) {
          var px = p[0] * W, base = H * 0.95, ph = H * p[1];
          ctx.fillRect(px - 1, base - ph * 0.1, 2, ph * 0.1);
          for (var s = 0; s < 3; s++) {
            var top = base - ph + s * ph * 0.3, half = ph * 0.14 * (1 + s * 0.55);
            ctx.beginPath(); ctx.moveTo(px, top); ctx.lineTo(px - half, top + ph * 0.42); ctx.lineTo(px + half, top + ph * 0.42); ctx.closePath(); ctx.fill();
          }
        });
      };
    },
    forest: function () {
      var flies = [], trunks = [], i;
      for (i = 0; i < 46; i++) flies.push({ x: Math.random(), y: rnd(0.45, 0.95), p: rnd(0, 6.28), sp: rnd(0.15, 0.5), r: rnd(1.2, 2.6) });
      for (i = 0; i < 22; i++) trunks.push([Math.random(), rnd(0.012, 0.05), Math.random()]);
      trunks.sort(function (a, b) { return a[2] - b[2]; });
      return function (ctx, W, H, t) {
        ctx.fillStyle = skyGrad(ctx, H, [[0, "#0b1f2a"], [0.5, "#16384a"], [1, "#0c2a2a"]]); ctx.fillRect(0, 0, W, H);
        ctx.globalCompositeOperation = "lighter";
        for (var r = 0; r < 5; r++) {
          var rx = W * (0.15 + r * 0.19) + Math.sin(t * 0.2 + r) * W * 0.02;
          var rg = ctx.createLinearGradient(rx, 0, rx + W * 0.2, H);
          rg.addColorStop(0, "rgba(180,255,220,.16)"); rg.addColorStop(1, "rgba(180,255,220,0)");
          ctx.fillStyle = rg; ctx.beginPath(); ctx.moveTo(rx, 0); ctx.lineTo(rx + W * 0.06, 0); ctx.lineTo(rx + W * 0.3, H); ctx.lineTo(rx + W * 0.16, H); ctx.closePath(); ctx.fill();
        }
        ctx.globalCompositeOperation = "source-over";
        trunks.forEach(function (tr) {
          ctx.fillStyle = "rgba(4,16,16," + (0.3 + tr[2] * 0.65) + ")";
          ctx.fillRect(tr[0] * W, 0, tr[1] * W * (0.4 + tr[2]), H);
        });
        var fog = ctx.createLinearGradient(0, H * 0.6, 0, H);
        fog.addColorStop(0, "rgba(150,210,200,0)"); fog.addColorStop(1, "rgba(150,210,200,.22)");
        ctx.fillStyle = fog; ctx.fillRect(0, H * 0.6, W, H * 0.4);
        ridge(ctx, W, H, 0.95, 0.03, 0.01, 2.2, "#03100f");
        ctx.globalCompositeOperation = "lighter";
        flies.forEach(function (f) {
          var fx = (f.x + Math.sin(t * f.sp + f.p) * 0.03) * W, fy = (f.y + Math.cos(t * f.sp * 1.3 + f.p) * 0.02) * H;
          var a = 0.3 + 0.7 * Math.abs(Math.sin(t * 0.9 + f.p)), rr = f.r * 7;
          var g = ctx.createRadialGradient(fx, fy, 0, fx, fy, rr);
          g.addColorStop(0, "rgba(220,255,140," + a + ")"); g.addColorStop(1, "rgba(220,255,140,0)");
          ctx.fillStyle = g; ctx.fillRect(fx - rr, fy - rr, rr * 2, rr * 2);
        });
        ctx.globalCompositeOperation = "source-over";
      };
    }
  };
  function runScene(draw) {
    var c = document.createElement("canvas");
    bgWrap.appendChild(c);
    var ctx = c.getContext("2d");
    function rs() { c.width = Math.max(320, Math.floor(window.innerWidth / 2)); c.height = Math.max(180, Math.floor(window.innerHeight / 2)); }
    rs();
    window.addEventListener("resize", rs);
    var t0 = performance.now(), last = 0, raf = 0, stopped = false;
    function frame(now) {
      if (stopped) return;
      raf = requestAnimationFrame(frame);
      if (document.hidden || now - last < 33) return;
      last = now;
      draw(ctx, c.width, c.height, (now - t0) / 1000);
    }
    raf = requestAnimationFrame(frame);
    sceneStop = function () { stopped = true; cancelAnimationFrame(raf); window.removeEventListener("resize", rs); };
  }
  function isVideo(src) {
    var p = (src || "").toLowerCase().split("?")[0].split("#")[0];
    return [".webm", ".mp4", ".ogv", ".m4v", ".mov"].some(function (e) { return p.slice(-e.length) === e; });
  }
  function showHint(text) { bgHint.textContent = text; bgHint.style.display = "block"; setTimeout(function () { bgHint.style.display = "none"; }, 9000); }
  function setBackground(cfg) {
    if (sceneStop) { sceneStop(); sceneStop = null; }
    bgWrap.innerHTML = "";
    bgHint.style.display = "none";
    BG = cfg || { type: "none" };
    document.body.classList.toggle("hasbg", hasBg());
    document.documentElement.classList.toggle("hasbg", hasBg());
    dimEl.style.opacity = hasBg() ? (BG.dim || 0) / 100 : 0;
    applyTheme();
    if (!hasBg()) return;
    if (BG.type === "scene") { var f = SCENES[BG.value]; if (f) runScene(f()); return; }
    var src = BG.type === "file" ? encodeURIComponent(BG.value) : BG.value;
    if (isVideo(BG.value)) {
      var v = document.createElement("video");
      v.autoplay = true; v.loop = true; v.muted = true; v.playsInline = true; v.setAttribute("muted", "");
      v.onerror = function () { showHint("Видео не воспроизводится. Нужен формат WebM (VP9): MP4 с кодеком H.264 в surf не поддерживается."); };
      v.src = src; bgWrap.appendChild(v);
      var pr = v.play(); if (pr && pr.catch) pr.catch(function () {});
    } else {
      var im = document.createElement("img");
      im.onerror = function () { showHint("Не удалось загрузить фон."); };
      im.src = src; bgWrap.appendChild(im);
    }
  }
  function setDim(n) { BG.dim = n; if (hasBg()) dimEl.style.opacity = n / 100; }
  setBackground(BG);
  render();
  setWinter(WINTER);
</script>
</body>
</html>
"""


def build_start_html(shortcuts, winter, engine="google", extra=None):
    extra = extra or {}

    def lit(value):
        text = json.dumps(value, ensure_ascii=False).replace("</", "<\\/")
        return text.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")

    html = START_HTML.replace("__SHORTCUTS__", lit(shortcuts))
    html = html.replace("__WINTER__", "true" if winter else "false")
    html = html.replace("__ENGINE__", engine if engine in ("google", "surf") else "google")
    html = html.replace("__TZ__", lit(extra.get("tz", "")))
    html = html.replace("__HOUR12__", "true" if extra.get("hour12") else "false")
    html = html.replace("__BG__", lit(extra.get("bg", {"type": "none", "value": "", "dim": 25})))
    return html.replace("__AIMODE__", "true" if extra.get("aimode") else "false")


# ---------- Тема оформления окна ----------
STYLE = """
QMainWindow, QWidget, QDialog { background: #0a1426; color: #e6f1ff; }
QLabel { background: transparent; }

QToolBar {
    background: #0d1b33; border: none; padding: 8px 10px; spacing: 6px;
    border-bottom: 1px solid #16294a;
}
QToolButton {
    background: transparent; color: #9fc4ee; border: none; border-radius: 10px;
    padding: 6px 12px; font-size: 18px; font-weight: bold;
}
QToolButton:hover { background: #17305a; color: #ffffff; }
QToolButton:pressed { background: #1f4380; }

QLineEdit {
    background: #12254a; color: #f1f7ff; border: 1px solid #1c3563;
    border-radius: 16px; padding: 8px 16px; font-size: 14px;
    selection-background-color: #38bdf8; selection-color: #04121f;
}
QLineEdit:focus { border: 1px solid #38bdf8; background: #162c57; }

QTabWidget::pane { border: none; background: #0a1426; }
QTabBar { background: #0a1426; }
QTabBar::tab {
    background: #0f2040; color: #86a8d4; padding: 9px 14px 9px 16px; margin: 6px 2px 0 2px;
    border-top-left-radius: 12px; border-top-right-radius: 12px;
    min-width: 120px; max-width: 220px; font-size: 13px;
}
QTabBar::tab:hover { background: #16305c; color: #fff; }
QTabBar::tab:selected {
    background: #0d1b33; color: #67e8f9; border-bottom: 2px solid #38bdf8;
}

/* Кнопка закрытия вкладки и кнопка «+» рядом с вкладками, как в Chrome */
QToolButton#tabClose {
    background: transparent; color: #86a8d4; border-radius: 10px;
    padding: 0; font-size: 11px; font-weight: bold;
}
QToolButton#tabClose:hover { background: #ef4444; color: #ffffff; }
QToolButton#tabPlus {
    background: transparent; color: #9fc4ee; border-radius: 15px;
    padding: 0; font-size: 22px; font-weight: normal;
}
QToolButton#tabPlus:hover { background: #17305a; color: #ffffff; }

QScrollBar:vertical { background: #0a1426; width: 10px; }
QScrollBar::handle:vertical { background: #24457c; border-radius: 5px; min-height: 30px; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; }

/* Окно настроек */
QLabel#dlgTitle { font-size: 22px; font-weight: bold; color: #ffffff; }
QFrame#card, QFrame#dlRow {
    background: #0f2040; border: 1px solid #1c3563; border-radius: 14px;
}
QLabel#rowName { font-size: 14px; font-weight: bold; color: #e6f1ff; }
QLabel#cardTitle { font-size: 15px; font-weight: bold; color: #e6f1ff; }
QLabel#muted { font-size: 12px; color: #86a8d4; }
QPushButton {
    background: #17305a; color: #e6f1ff; border: none; border-radius: 10px;
    padding: 7px 16px; font-size: 13px;
}
QPushButton:hover { background: #1f4380; }
QPushButton:disabled { background: #122340; color: #5d7aa3; }
QPushButton#danger { background: #3a1f2e; color: #fca5a5; }
QPushButton#danger:hover { background: #ef4444; color: #ffffff; }

QProgressBar { background: #12254a; border: none; border-radius: 4px; min-height: 8px; max-height: 8px; }
QProgressBar::chunk { background: #38bdf8; border-radius: 4px; }

QScrollArea { border: none; background: transparent; }
QTextEdit {
    background: #12254a; color: #e6f1ff; border: 1px solid #1c3563;
    border-radius: 10px; padding: 6px;
}
QMenu { background: #0f2040; color: #e6f1ff; border: 1px solid #1c3563; padding: 6px; border-radius: 10px; }
QMenu::item { padding: 8px 26px 8px 16px; border-radius: 8px; }
QMenu::item:selected { background: #17305a; }
QMenu::item:disabled { color: #5d7aa3; }
QMenu::separator { height: 1px; background: #1c3563; margin: 6px 8px; }
QToolButton::menu-indicator { image: none; width: 0px; }

QComboBox {
    background: #12254a; color: #e6f1ff; border: 1px solid #1c3563;
    border-radius: 10px; padding: 6px 12px; min-height: 22px;
}
QComboBox:hover { border-color: #38bdf8; }
QComboBox::drop-down { border: none; width: 22px; }
QComboBox QAbstractItemView {
    background: #0f2040; color: #e6f1ff; border: 1px solid #1c3563;
    selection-background-color: #17305a; outline: 0;
}
QDockWidget { background: #0a1426; }
QListWidget#nav { background: #0d1b33; border: 1px solid #16294a; border-radius: 14px; padding: 8px; outline: 0; }
QListWidget#nav::item { padding: 12px 14px; border-radius: 10px; color: #9fc4ee; margin: 2px 0; font-size: 14px; }
QListWidget#nav::item:hover { background: #122a4d; }
QListWidget#nav::item:selected { background: #17305a; color: #ffffff; }
QListWidget#plain, QTreeWidget#plain {
    background: #0f2040; border: 1px solid #1c3563; border-radius: 12px; color: #e6f1ff; padding: 4px; outline: 0;
}
QListWidget#plain::item { padding: 8px 10px; border-radius: 8px; }
QListWidget#plain::item:selected, QTreeWidget#plain::item:selected { background: #17305a; }
QHeaderView::section { background: #0d1b33; color: #86a8d4; border: none; padding: 6px 8px; }
QFrame#notice { background: #12254a; border-bottom: 1px solid #1c3563; }
QLabel#noticeText { color: #e6f1ff; font-size: 13px; }
QSlider::groove:horizontal { height: 6px; background: #12254a; border-radius: 3px; }
QSlider::sub-page:horizontal { background: #38bdf8; border-radius: 3px; }
QSlider::handle:horizontal { background: #ffffff; width: 16px; height: 16px; margin: -5px 0; border-radius: 8px; }
QPlainTextEdit {
    background: #0a1730; color: #e6f1ff; border: 1px solid #1c3563; border-radius: 10px;
    selection-background-color: #38bdf8; selection-color: #04121f;
}
QCheckBox { color: #e6f1ff; spacing: 8px; }
QCheckBox::indicator { width: 18px; height: 18px; border-radius: 5px; border: 1px solid #1c3563; background: #12254a; }
QCheckBox::indicator:checked { background: #38bdf8; border-color: #38bdf8; }
QDockWidget { color: #e6f1ff; }
QDockWidget::title { background: #0d1b33; padding: 8px 12px; border-bottom: 1px solid #16294a; }
QLineEdit QToolButton { background: transparent; padding: 0 4px; border-radius: 8px; }
QLineEdit QToolButton:hover { background: #17305a; }
QPushButton#primary {
    background: #38bdf8; color: #04121f; border: none; border-radius: 12px;
    padding: 10px 26px; font-size: 14px; font-weight: bold;
}
QPushButton#primary:hover { background: #67e8f9; }
"""


def make_icon():
    """Иконка surf: градиентный квадрат с белыми волнами."""
    import math

    pix = QPixmap(256, 256)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    grad = QLinearGradient(0, 0, 256, 256)
    grad.setColorAt(0.0, QColor("#38bdf8"))
    grad.setColorAt(1.0, QColor("#6366f1"))
    p.setBrush(grad)
    p.setPen(Qt.PenStyle.NoPen)
    p.drawRoundedRect(8, 8, 240, 240, 60, 60)

    for offset, alpha in ((0, 255), (52, 150)):
        path = QPainterPath()
        for i, x in enumerate(range(44, 213, 4)):
            y = 108 + offset + 26 * math.sin((x - 44) / 168 * 2 * math.pi)
            path.moveTo(x, y) if i == 0 else path.lineTo(x, y)
        pen = QPen(QColor(255, 255, 255, alpha), 22)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
    p.end()
    return QIcon(pix)


class Toggle(QCheckBox):
    """Красивый переключатель (как в мобильных настройках)."""

    def __init__(self, checked=False):
        super().__init__()
        self.setChecked(checked)
        self.setFixedSize(52, 28)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        if not self.isEnabled():
            p.setBrush(QColor("#2b3a55"))
        else:
            p.setBrush(QColor("#38bdf8") if self.isChecked() else QColor("#24457c"))
        p.drawRoundedRect(0, 0, 52, 28, 14, 14)
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(28 if self.isChecked() else 4, 4, 20, 20)


class DownloadRow(QFrame):
    """Одна строка в окне загрузок."""

    def __init__(self, request):
        super().__init__()
        self.setObjectName("dlRow")
        self.request = request
        self.path = Path(request.downloadDirectory()) / request.downloadFileName()
        self.done = False
        self._last_t = time.monotonic()
        self._last_b = 0
        self._speed = 0.0

        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(8)

        top = QHBoxLayout()
        top.setSpacing(8)
        self.name = QLabel(self.path.name)
        self.name.setObjectName("rowName")
        self.name.setToolTip(str(self.path))
        self.name.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        top.addWidget(self.name, 1)

        self.btn_open = QPushButton("Открыть")
        self.btn_open.clicked.connect(self.open_file)
        self.btn_folder = QPushButton("Папка")
        self.btn_folder.clicked.connect(self.show_in_folder)
        self.btn_cancel = QPushButton("Отмена")
        self.btn_cancel.setObjectName("danger")
        self.btn_cancel.clicked.connect(self.cancel)
        for b in (self.btn_open, self.btn_folder, self.btn_cancel):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            top.addWidget(b)
        lay.addLayout(top)

        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        lay.addWidget(self.bar)

        self.info = QLabel()
        self.info.setObjectName("muted")
        lay.addWidget(self.info)

        request.receivedBytesChanged.connect(self.refresh)
        request.totalBytesChanged.connect(self.refresh)
        request.stateChanged.connect(self.refresh)
        request.isFinishedChanged.connect(self.refresh)
        self.refresh()

    def refresh(self, *_args):
        S = QWebEngineDownloadRequest.DownloadState
        try:
            state = self.request.state()
            received = self.request.receivedBytes()
            total = self.request.totalBytes()
            reason = (self.request.interruptReasonString()
                      if state == S.DownloadInterrupted else "")
        except RuntimeError:  # объект загрузки уже удалён
            return

        running = state in (S.DownloadRequested, S.DownloadInProgress)
        self.btn_cancel.setVisible(running)
        self.btn_open.setVisible(state == S.DownloadCompleted)
        self.btn_folder.setVisible(state == S.DownloadCompleted)

        if running:
            now = time.monotonic()
            if now - self._last_t >= 0.6:
                self._speed = (received - self._last_b) / (now - self._last_t)
                self._last_t, self._last_b = now, received
            if total > 0:
                self.bar.setRange(0, 100)
                self.bar.setValue(int(received * 100 / total))
                text = "%s из %s" % (format_size(received), format_size(total))
            else:
                self.bar.setRange(0, 0)
                text = format_size(received)
            if self._speed > 0:
                text += "  ·  %s/с" % format_size(self._speed)
            self.info.setText(text)
        else:
            self.done = True
            self.bar.setRange(0, 100)
            if state == S.DownloadCompleted:
                self.bar.setValue(100)
                self.info.setText("Готово  ·  %s" % format_size(total if total > 0 else received))
            elif state == S.DownloadCancelled:
                self.bar.setValue(0)
                self.info.setText("Отменено")
            else:
                self.bar.setValue(0)
                self.info.setText("Ошибка загрузки" + (": " + reason if reason else ""))

    def cancel(self):
        try:
            self.request.cancel()
        except RuntimeError:
            pass

    def open_file(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.path)))

    def show_in_folder(self):
        if sys.platform == "win32":
            subprocess.Popen('explorer /select,"%s"' % self.path)
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.path.parent)))


class DownloadsDialog(QDialog):
    """Окно со списком загрузок (не блокирует браузер)."""

    def __init__(self, browser):
        super().__init__(browser)
        self.browser = browser
        self.setWindowTitle("Загрузки")
        self.resize(600, 500)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 22, 24, 18)
        lay.setSpacing(14)

        title = QLabel("Загрузки")
        title.setObjectName("dlgTitle")
        lay.addWidget(title)

        self.empty = QLabel("Пока ничего не скачано")
        self.empty.setObjectName("muted")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.empty, 1)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        container = QWidget()
        self.rows = QVBoxLayout(container)
        self.rows.setContentsMargins(0, 0, 8, 0)
        self.rows.setSpacing(10)
        self.rows.addStretch(1)
        self.scroll.setWidget(container)
        lay.addWidget(self.scroll, 1)

        bottom = QHBoxLayout()
        open_dir = QPushButton("Открыть папку загрузок")
        open_dir.clicked.connect(self.open_folder)
        clear = QPushButton("Очистить список")
        clear.clicked.connect(self.clear_finished)
        close = QPushButton("Закрыть")
        close.setObjectName("primary")
        close.clicked.connect(self.close)
        bottom.addWidget(open_dir)
        bottom.addWidget(clear)
        bottom.addStretch(1)
        bottom.addWidget(close)
        lay.addLayout(bottom)
        self._update_empty()

    def _row_widgets(self):
        out = []
        for i in range(self.rows.count()):
            w = self.rows.itemAt(i).widget()
            if isinstance(w, DownloadRow):
                out.append(w)
        return out

    def _update_empty(self):
        has_rows = bool(self._row_widgets())
        self.empty.setVisible(not has_rows)
        self.scroll.setVisible(has_rows)

    def add_download(self, request):
        self.rows.insertWidget(0, DownloadRow(request))
        self._update_empty()

    def clear_finished(self):
        for row in self._row_widgets():
            if row.done:
                self.rows.removeWidget(row)
                row.deleteLater()
        self._update_empty()

    def open_folder(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(self.browser.download_dir()))


class AIClient(QObject):
    """Запросы к OpenAI-совместимому API: чат (потоком), список моделей, распознавание речи."""

    chunk = pyqtSignal(str)
    chat_done = pyqtSignal()
    chat_failed = pyqtSignal(str)

    def __init__(self, browser):
        super().__init__(browser)
        self.browser = browser
        self.nam = QNetworkAccessManager(self)
        self._reply = None
        self._buf = b""
        self._raw = b""
        self._canceled = False
        self._timed_out = False
        self._watch = QTimer(self)
        self._watch.setSingleShot(True)
        self._watch.timeout.connect(self._on_timeout)

    def _req(self, url, key, json_body=True, timeout=0):
        req = QNetworkRequest(QUrl(url))
        req.setRawHeader(b"User-Agent", b"surf-browser")
        if key:
            req.setRawHeader(b"Authorization", ("Bearer " + key).encode("utf-8"))
        if json_body:
            req.setHeader(QNetworkRequest.KnownHeaders.ContentTypeHeader, "application/json")
        if timeout:
            req.setTransferTimeout(timeout)
        return req

    # ---- чат (потоковый ответ) ----
    def chat(self, messages):
        cfg = ai_config(self.browser.settings)
        self._buf = b""
        self._raw = b""
        self._canceled = False
        self._timed_out = False
        body = json.dumps({
            "model": cfg["model"], "messages": messages,
            "stream": True, "temperature": 0.6,
        }).encode("utf-8")
        reply = self.nam.post(self._req(cfg["base"] + "/chat/completions", cfg["key"]), body)
        self._reply = reply
        reply.readyRead.connect(lambda: self._on_ready(reply))
        reply.finished.connect(lambda: self._on_finished(reply))
        self._watch.start(60000)

    def cancel(self):
        if self._reply is not None:
            self._canceled = True
            self._reply.abort()

    def _on_timeout(self):
        if self._reply is not None:
            self._timed_out = True
            self._reply.abort()

    def _on_ready(self, reply):
        self._watch.start(60000)
        data = bytes(reply.readAll())
        if len(self._raw) < 20000:
            self._raw += data
        self._buf += data
        while b"\n" in self._buf:
            line, self._buf = self._buf.split(b"\n", 1)
            self._handle_line(line.strip())

    def _handle_line(self, line):
        if not line.startswith(b"data:"):
            return
        payload = line[5:].strip()
        if not payload or payload == b"[DONE]":
            return
        try:
            delta = json.loads(payload.decode("utf-8"))["choices"][0].get("delta", {}).get("content")
        except Exception:  # noqa: BLE001
            return
        if delta:
            self.chunk.emit(delta)

    def _on_finished(self, reply):
        self._watch.stop()
        status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
        status = int(status) if status is not None else 0
        error = reply.error()
        text = reply.errorString()
        self._on_ready(reply)
        if self._buf.strip():
            self._handle_line(self._buf.strip())
            self._buf = b""
        reply.deleteLater()
        self._reply = None
        if self._timed_out:
            self.chat_failed.emit("Сервер долго не отвечает. Попробуйте ещё раз.")
        elif self._canceled:
            self.chat_done.emit()
        elif error != QNetworkReply.NetworkError.NoError or status >= 400:
            self.chat_failed.emit(api_error_text(status, self._raw) or text)
        else:
            self.chat_done.emit()

    # ---- список моделей ----
    def list_models(self, on_ok, on_err):
        cfg = ai_config(self.browser.settings)
        if not cfg["base"]:
            on_err("Не указан адрес сервера.")
            return
        reply = self.nam.get(self._req(cfg["base"] + "/models", cfg["key"], False, 20000))
        reply.finished.connect(lambda: self._on_models(reply, cfg["provider"], on_ok, on_err))

    def _on_models(self, reply, provider, on_ok, on_err):
        status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
        status = int(status) if status is not None else 0
        body = bytes(reply.readAll())
        failed = reply.error() != QNetworkReply.NetworkError.NoError or status >= 400
        text = reply.errorString()
        reply.deleteLater()
        if failed:
            on_err(api_error_text(status, body) or text)
            return
        try:
            data = json.loads(body.decode("utf-8"))
            items = data.get("data", []) if isinstance(data, dict) else data
            ids = []
            for m in items:
                mid = str(m.get("id", "")) if isinstance(m, dict) else ""
                mid = mid.removeprefix("models/")
                low = mid.lower()
                if not mid or any(w in low for w in (
                        "whisper", "tts", "guard", "embed", "orpheus", "playai", "imagen", "veo")):
                    continue
                if provider == "openrouter" and not mid.endswith(":free"):
                    continue
                if provider == "gemini" and "gemini" not in low:
                    continue
                ids.append(mid)
            on_ok(sorted(set(ids)))
        except Exception as e:  # noqa: BLE001
            on_err("Не удалось разобрать ответ сервера: %s" % e)

    # ---- распознавание речи ----
    def transcribe(self, wav, on_ok, on_err):
        cfg = voice_config(self.browser.settings)
        mp = QHttpMultiPart(QHttpMultiPart.ContentType.FormDataType)

        def text_part(name, value):
            part = QHttpPart()
            part.setHeader(QNetworkRequest.KnownHeaders.ContentDispositionHeader,
                           'form-data; name="%s"' % name)
            part.setBody(value.encode("utf-8"))
            mp.append(part)

        text_part("model", cfg["model"])
        text_part("response_format", "json")
        text_part("temperature", "0")
        if cfg["lang"]:
            text_part("language", cfg["lang"])
        filepart = QHttpPart()
        filepart.setHeader(QNetworkRequest.KnownHeaders.ContentTypeHeader, "audio/wav")
        filepart.setHeader(QNetworkRequest.KnownHeaders.ContentDispositionHeader,
                           'form-data; name="file"; filename="voice.wav"')
        filepart.setBody(wav)
        mp.append(filepart)

        req = self._req(cfg["base"] + "/audio/transcriptions", cfg["key"], False, 40000)
        reply = self.nam.post(req, mp)
        mp.setParent(reply)
        reply.finished.connect(lambda: self._on_transcribed(reply, on_ok, on_err))

    def _on_transcribed(self, reply, on_ok, on_err):
        status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
        status = int(status) if status is not None else 0
        body = bytes(reply.readAll())
        failed = reply.error() != QNetworkReply.NetworkError.NoError or status >= 400
        text = reply.errorString()
        reply.deleteLater()
        if failed:
            on_err(api_error_text(status, body) or text)
            return
        try:
            on_ok(str(json.loads(body.decode("utf-8")).get("text", "")).strip())
        except Exception as e:  # noqa: BLE001
            on_err("Не удалось разобрать ответ сервера: %s" % e)


class VoiceRecorder(QObject):
    """Запись с микрофона. Сама останавливается, когда вы замолчали."""

    level = pyqtSignal(float)
    recorded = pyqtSignal(bytes)   # готовый WAV
    failed = pyqtSignal(str)

    MAX_SECONDS = 25.0
    SILENCE_SECONDS = 1.5
    NO_SPEECH_SECONDS = 8.0

    def __init__(self, parent=None):
        super().__init__(parent)
        self.rate, self.channels, self.kind = 16000, 1, "int16"
        self.pcm = bytearray()
        self.active = False
        self.heard = False
        self.silent_for = 0.0
        self.total = 0.0
        self.noise = 1.0
        self._src = None
        self._io = None
        self._watch = QTimer(self)
        self._watch.setSingleShot(True)
        self._watch.timeout.connect(self._no_data)

    def start(self):
        reason = self._open_device()
        if reason:
            self.failed.emit(reason)
            return False
        self.active = True
        self._watch.start(3500)
        return True

    def _open_device(self):
        """Открывает микрофон. Возвращает текст ошибки или пустую строку."""
        try:
            from PyQt6.QtMultimedia import QAudioFormat, QAudioSource, QMediaDevices
        except ImportError:
            return MULTIMEDIA_HELP
        device = QMediaDevices.defaultAudioInput()
        if device.isNull():
            return "Микрофон не найден. Подключите микрофон и проверьте, что он выбран в Windows."
        fmt = QAudioFormat()
        fmt.setSampleRate(16000)
        fmt.setChannelCount(1)
        fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
        if not device.isFormatSupported(fmt):
            fmt = device.preferredFormat()
        S = QAudioFormat.SampleFormat
        kinds = {S.UInt8: "uint8", S.Int16: "int16", S.Int32: "int32", S.Float: "float"}
        self.rate, self.channels = fmt.sampleRate(), fmt.channelCount()
        self.kind = kinds.get(fmt.sampleFormat(), "int16")
        self._src = QAudioSource(device, fmt, self)
        self._io = self._src.start()
        if self._io is None:
            return "Не удалось открыть микрофон."
        self._io.readyRead.connect(self._on_ready)
        return ""

    def _on_ready(self):
        if self._io is not None:
            self.feed(bytes(self._io.readAll()))

    def _to_int16(self, raw):
        if self.kind == "int16":
            a = array("h")
            a.frombytes(raw[: len(raw) // 2 * 2])
            return a
        if self.kind == "uint8":
            return array("h", [(b - 128) * 256 for b in raw])
        a = array("i" if self.kind == "int32" else "f")
        a.frombytes(raw[: len(raw) // 4 * 4])
        if self.kind == "int32":
            return array("h", [v >> 16 for v in a])
        return array("h", [int(max(-1.0, min(1.0, v)) * 32767) for v in a])

    def feed(self, raw):
        """Обрабатывает кусок звука (вызывается при поступлении данных)."""
        if not self.active or not raw:
            return
        self._watch.stop()
        samples = self._to_int16(raw)
        n = len(samples)
        if n == 0:
            return
        self.pcm += samples.tobytes()
        seconds = n / float(self.rate * self.channels)
        self.total += seconds
        rms = (sum(x * x for x in samples) / n) ** 0.5 / 32768.0
        self.level.emit(min(1.0, rms * 6))
        if self.total <= 0.4:
            self.noise = min(self.noise, rms)  # измеряем фоновый шум
            return
        if rms > max(0.015, self.noise * 3):
            self.heard = True
            self.silent_for = 0.0
        elif self.heard:
            self.silent_for += seconds
        if self.heard and self.silent_for >= self.SILENCE_SECONDS:
            self.stop()
        elif not self.heard and self.total >= self.NO_SPEECH_SECONDS:
            self.stop()
        elif self.total >= self.MAX_SECONDS:
            self.stop()

    def _stop_source(self):
        self._watch.stop()
        try:
            if self._src is not None:
                self._src.stop()
        except Exception:  # noqa: BLE001
            pass

    def stop(self):
        if not self.active:
            return
        self.active = False
        self._stop_source()
        if not self.heard:
            self.failed.emit("Не услышал речь. Попробуйте ещё раз и говорите ближе к микрофону.")
            return
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(self.channels)
            w.setsampwidth(2)
            w.setframerate(self.rate)
            w.writeframes(bytes(self.pcm))
        self.recorded.emit(buf.getvalue())

    def cancel(self):
        self.active = False
        self._stop_source()

    def _no_data(self):
        if self.active and not self.pcm:
            self.active = False
            self._stop_source()
            self.failed.emit(
                "Микрофон не передаёт звук. Проверьте: Параметры Windows → Конфиденциальность → "
                "Микрофон → разрешите доступ классическим приложениям.")


class VoiceDialog(QDialog):
    """Окно «Говорите…» с индикатором громкости."""

    def __init__(self, parent, recorder):
        super().__init__(parent)
        self.recorder = recorder
        self.setWindowTitle("Голосовой ввод")
        self.setFixedWidth(360)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 22, 26, 20)
        lay.setSpacing(10)

        self.icon = QLabel("🎤")
        self.icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.icon.setStyleSheet("font-size: 54px;")
        lay.addWidget(self.icon)

        self.title = QLabel("Говорите…")
        self.title.setObjectName("cardTitle")
        self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.title)

        self.sub = QLabel("Остановлюсь сам, когда вы замолчите")
        self.sub.setObjectName("muted")
        self.sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.sub)

        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setTextVisible(False)
        lay.addWidget(self.bar)

        row = QHBoxLayout()
        self.cancel_btn = QPushButton("Отмена")
        self.cancel_btn.clicked.connect(self.reject)
        self.done_btn = QPushButton("Готово")
        self.done_btn.setObjectName("primary")
        self.done_btn.clicked.connect(recorder.stop)
        row.addWidget(self.cancel_btn)
        row.addStretch(1)
        row.addWidget(self.done_btn)
        lay.addLayout(row)
        recorder.level.connect(lambda v: self.bar.setValue(int(v * 100)))

    def show_processing(self):
        self.title.setText("Распознаю речь…")
        self.sub.setText("")
        self.bar.setRange(0, 0)
        self.done_btn.setEnabled(False)


AI_HTML = r"""
<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="utf-8">
<title>surf ИИ</title>
<style>
  :root { --bg:#0a1426; --panel:#0f2040; --line:#1c3563; --text:#e6f1ff; --muted:#86a8d4;
          --accent:#38bdf8; --user:#17408a; --code:#081226; }
  body.winter { --bg:#cfd4da; --panel:#e8ebef; --line:#b3bac3; --text:#1f2937; --muted:#5b6573;
                --accent:#3f66a8; --user:#c9d6ea; --code:#dfe3e8; }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  html, body { height: 100%; }
  body { font-family: "Segoe UI", Arial, sans-serif; font-size: 14px; background: var(--bg);
         color: var(--text); display: flex; flex-direction: column; }
  header { display: flex; align-items: center; gap: 6px; padding: 12px 14px; border-bottom: 1px solid var(--line); }
  header .title { flex: 1; font-weight: 700; font-size: 16px; }
  header .title small { display: block; font-weight: 400; font-size: 11px; color: var(--muted); }
  .ibtn { border: none; background: transparent; color: var(--muted); font-size: 16px;
          width: 32px; height: 32px; border-radius: 10px; cursor: pointer; }
  .ibtn:hover { background: var(--panel); color: var(--text); }
  .chips { display: flex; gap: 6px; flex-wrap: wrap; padding: 10px 14px 0; }
  .chip { border: 1px solid var(--line); background: var(--panel); color: var(--text);
          border-radius: 999px; padding: 6px 12px; font-size: 12px; cursor: pointer; }
  .chip:hover { border-color: var(--accent); }
  #msgs { flex: 1; overflow-y: auto; padding: 14px; display: flex; flex-direction: column; gap: 12px; }
  .msg { max-width: 94%; padding: 10px 13px; border-radius: 14px; line-height: 1.5; overflow-wrap: anywhere; }
  .msg.user { align-self: flex-end; background: var(--user); border-bottom-right-radius: 4px; white-space: pre-wrap; }
  .msg.ai { align-self: flex-start; background: var(--panel); border: 1px solid var(--line); border-bottom-left-radius: 4px; }
  .msg.ai p { margin: 0 0 8px; } .msg.ai p:last-child { margin: 0; }
  .msg.ai ul, .msg.ai ol { margin: 4px 0 8px 20px; }
  .msg.ai h3, .msg.ai h4, .msg.ai h5, .msg.ai h6 { margin: 8px 0 4px; font-size: 14px; }
  .msg.ai code { background: var(--code); padding: 1px 5px; border-radius: 5px; font-family: Consolas, monospace; font-size: 12.5px; }
  .msg.ai pre { background: var(--code); padding: 10px; border-radius: 10px; overflow-x: auto; margin: 6px 0; }
  .msg.ai pre code { padding: 0; background: none; }
  .msg.ai a { color: var(--accent); }
  .msg.err { align-self: stretch; background: #3a1f2e; border: 1px solid #7f1d1d; color: #fecaca; font-size: 13px; }
  body.winter .msg.err { background: #f3d9d9; color: #7f1d1d; border-color: #e2a3a3; }
  .copy { display: block; margin-top: 6px; border: none; background: transparent; color: var(--muted); font-size: 12px; cursor: pointer; }
  .copy:hover { color: var(--accent); }
  .typing::after { content: "▍"; animation: blink 1s infinite; }
  @keyframes blink { 50% { opacity: 0; } }
  .welcome { margin: auto 0; text-align: center; color: var(--muted); padding: 20px; line-height: 1.5; }
  .welcome .big { font-size: 40px; }
  .welcome h2 { color: var(--text); margin: 8px 0; font-size: 18px; }
  .welcome button { margin-top: 14px; border: none; border-radius: 12px; padding: 10px 18px; cursor: pointer;
                    background: var(--accent); color: #04121f; font-weight: 700; font-size: 13px; }
  footer { padding: 10px 14px 14px; border-top: 1px solid var(--line); display: flex; gap: 8px; align-items: flex-end; }
  textarea { flex: 1; resize: none; min-height: 40px; max-height: 120px; padding: 10px 12px; border-radius: 14px;
             border: 1px solid var(--line); background: var(--panel); color: var(--text); font: inherit; outline: none; }
  textarea:focus { border-color: var(--accent); }
  .sbtn { width: 40px; height: 40px; border-radius: 50%; cursor: pointer; font-size: 16px;
          background: var(--panel); color: var(--text); border: 1px solid var(--line); }
  .sbtn.send { background: var(--accent); color: #04121f; border-color: var(--accent); font-weight: 700; }
</style>
</head>
<body>
<header>
  <div class="title">✨ Режим ИИ<small id="model">—</small></div>
  <button class="ibtn" title="Новый чат" onclick="go('new')">🗑</button>
  <button class="ibtn" title="Настройки ИИ" onclick="go('settings')">⚙</button>
  <button class="ibtn" title="Закрыть" onclick="go('close')">✕</button>
</header>
<div class="chips">
  <button class="chip" onclick="go('page','mode=summary')">📄 Кратко о странице</button>
  <button class="chip" onclick="go('page','mode=translate')">🌐 Перевести страницу</button>
  <button class="chip" onclick="go('page','mode=explain')">💡 Объяснить просто</button>
</div>
<div id="msgs"></div>
<footer>
  <button class="sbtn" title="Голосовой ввод" onclick="go('voice')">🎤</button>
  <textarea id="inp" rows="1" placeholder="Спросите что угодно…"></textarea>
  <button class="sbtn send" id="sendBtn" title="Отправить">➤</button>
</footer>
<script>
  var busy = false, configured = false, cur = null, curText = "";
  var msgs = document.getElementById("msgs");
  var inp = document.getElementById("inp");
  var sendBtn = document.getElementById("sendBtn");

  function go(action, extra) {
    location.href = "surf://ai-" + action + "?" + (extra ? extra + "&" : "") + "t=" + Date.now();
  }
  function scrollDown() { msgs.scrollTop = msgs.scrollHeight; }

  /* ---- мини-markdown ---- */
  function esc(s) { return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;"); }
  function inline(s) {
    s = esc(s);
    s = s.replace(/`([^`]+)`/g, "<code>$1</code>");
    s = s.replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>");
    s = s.replace(/(^|[^*])\*([^*\n]+)\*/g, "$1<i>$2</i>");
    s = s.replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g, '<a href="$2">$1</a>');
    return s;
  }
  function md(text) {
    var lines = text.split("\n"), out = [], inCode = false, code = [], list = null, m;
    function closeList() { if (list) { out.push("</" + list + ">"); list = null; } }
    for (var i = 0; i < lines.length; i++) {
      var ln = lines[i];
      if (/^```/.test(ln)) {
        if (!inCode) { closeList(); inCode = true; code = []; }
        else { out.push("<pre><code>" + esc(code.join("\n")) + "</code></pre>"); inCode = false; }
        continue;
      }
      if (inCode) { code.push(ln); continue; }
      if ((m = ln.match(/^(#{1,4})\s+(.*)$/))) {
        closeList(); var h = m[1].length + 2; out.push("<h" + h + ">" + inline(m[2]) + "</h" + h + ">"); continue;
      }
      if ((m = ln.match(/^\s*[-*•]\s+(.*)$/))) {
        if (list !== "ul") { closeList(); out.push("<ul>"); list = "ul"; }
        out.push("<li>" + inline(m[1]) + "</li>"); continue;
      }
      if ((m = ln.match(/^\s*\d+[.)]\s+(.*)$/))) {
        if (list !== "ol") { closeList(); out.push("<ol>"); list = "ol"; }
        out.push("<li>" + inline(m[1]) + "</li>"); continue;
      }
      closeList();
      if (ln.trim() === "") continue;
      out.push("<p>" + inline(ln) + "</p>");
    }
    if (inCode) out.push("<pre><code>" + esc(code.join("\n")) + "</code></pre>");
    closeList();
    return out.join("");
  }

  /* ---- интерфейс ---- */
  function showWelcome() {
    msgs.innerHTML = "";
    var w = document.createElement("div");
    w.className = "welcome";
    if (configured) {
      w.innerHTML = '<div class="big">✨</div><h2>Чем помочь?</h2><p>Задайте вопрос, спросите про открытую страницу ' +
        'или выделите текст на сайте и выберите «Спросить ИИ» в меню правой кнопки мыши.</p>';
    } else {
      w.innerHTML = '<div class="big">🔑</div><h2>Нужен бесплатный API-ключ</h2><p>Получите ключ (например, у Groq — это бесплатно) ' +
        'и вставьте его в настройках.</p><button onclick="go(\'settings\')">Открыть настройки</button>';
    }
    msgs.appendChild(w);
  }
  function aiInit(state) {
    configured = !!state.configured;
    document.getElementById("model").textContent = configured ? state.model : "нужен API-ключ";
    document.body.classList.toggle("winter", !!state.winter);
    var only = msgs.children.length === 1 && msgs.firstChild.className === "welcome";
    if (msgs.children.length === 0 || only) showWelcome();
  }
  function clearWelcome() { var w = msgs.querySelector(".welcome"); if (w) w.remove(); }
  function addUser(text) {
    clearWelcome();
    var d = document.createElement("div"); d.className = "msg user"; d.textContent = text;
    msgs.appendChild(d); scrollDown();
  }
  function startAssistant() {
    clearWelcome();
    cur = document.createElement("div"); cur.className = "msg ai typing"; curText = "";
    msgs.appendChild(cur); scrollDown(); setBusy(true);
  }
  function delta(t) { if (!cur) return; curText += t; cur.innerHTML = md(curText); scrollDown(); }
  function finishAssistant() {
    if (cur) {
      cur.classList.remove("typing");
      if (curText.trim() === "") { cur.remove(); }
      else {
        var b = document.createElement("button"); b.className = "copy"; b.textContent = "Копировать";
        var txt = curText;
        b.onclick = function () { go("copy", "text=" + encodeURIComponent(txt)); b.textContent = "Скопировано ✓"; };
        cur.appendChild(b);
      }
    }
    cur = null; setBusy(false);
  }
  function showError(m) {
    clearWelcome();
    if (cur) { cur.classList.remove("typing"); if (curText.trim() === "") cur.remove(); cur = null; }
    var d = document.createElement("div"); d.className = "msg err"; d.textContent = m;
    msgs.appendChild(d); scrollDown(); setBusy(false);
  }
  function setBusy(b) { busy = b; sendBtn.textContent = b ? "■" : "➤"; sendBtn.title = b ? "Остановить" : "Отправить"; }
  function clearChat() { cur = null; setBusy(false); showWelcome(); }
  function setWinter(on) { document.body.classList.toggle("winter", !!on); }
  function autoGrow() { inp.style.height = "auto"; inp.style.height = Math.min(inp.scrollHeight, 120) + "px"; }
  function send() {
    if (busy) { go("stop"); return; }
    var t = inp.value.trim();
    if (!t) return;
    inp.value = ""; autoGrow();
    go("send", "text=" + encodeURIComponent(t));
  }
  sendBtn.onclick = send;
  inp.addEventListener("input", autoGrow);
  inp.addEventListener("keydown", function (e) {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); }
  });
  document.addEventListener("click", function (e) {
    var a = e.target.closest ? e.target.closest("a") : null;
    if (a && a.getAttribute("href")) { e.preventDefault(); go("open", "url=" + encodeURIComponent(a.getAttribute("href"))); }
  });
  showWelcome();
</script>
</body>
</html>
"""


# ---------- surf search: своя страница результатов ----------
# Источник результатов (без ключа). Страница открывается в скрытом движке Chromium,
# результаты вынимаются из неё и показываются в оформлении surf, без рекламы.
SURF_SEARCH_URL = "https://html.duckduckgo.com/html/?q="

EXTRACT_JS = r"""
(function () {
  function clean(s) { return (s || "").replace(/\s+/g, " ").trim(); }
  function real(href) {
    if (!href) return "";
    var m = href.match(/[?&]uddg=([^&]+)/);
    var u = m ? decodeURIComponent(m[1]) : href;
    if (u.indexOf("//") === 0) u = "https:" + u;
    return u;
  }
  var out = [], seen = {};
  document.querySelectorAll(".result, .web-result").forEach(function (r) {
    if (/result--ad/.test(r.className)) return;
    var a = r.querySelector("a.result__a");
    if (!a) return;
    var raw = a.getAttribute("href") || "";
    if (/\/y\.js/.test(raw)) return;
    var url = real(raw);
    if (!/^https?:\/\//.test(url) || /duckduckgo\.com\/y\.js/.test(url) || seen[url]) return;
    seen[url] = 1;
    var s = r.querySelector(".result__snippet");
    out.push({ title: clean(a.textContent), url: url, snippet: clean(s ? s.textContent : "") });
  });
  if (!out.length) {
    document.querySelectorAll('a[href*="uddg="]').forEach(function (a) {
      var url = real(a.getAttribute("href"));
      if (!/^https?:\/\//.test(url) || seen[url] || !clean(a.textContent)) return;
      seen[url] = 1;
      out.push({ title: clean(a.textContent), url: url, snippet: "" });
    });
  }
  var html = document.documentElement.innerHTML;
  var blocked = !out.length && (/anomaly/i.test(html) || !!document.querySelector(".anomaly-modal__modal"));
  return JSON.stringify({ results: out.slice(0, 30), blocked: blocked });
})()
"""


class SearchFetcher(QObject):
    """Достаёт результаты поиска через скрытую страницу. Запросы идут по очереди."""

    done = pyqtSignal(int, dict)   # номер запроса, {"results": [...]} или {"error": "..."}
    challenge = pyqtSignal(object)  # источник просит капчу: показать эту страницу пользователю
    challenge_over = pyqtSignal()
    TIMEOUT_MS = 20000
    CHALLENGE_MS = 300000  # 5 минут на прохождение проверки

    def __init__(self, parent=None):
        super().__init__(parent)
        self.queue = []
        self.job = None
        self.page = None
        self._challenge = False
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._on_timeout)

    def _new_page(self):
        if self.page is not None:
            self.page.deleteLater()
        self.page = QWebEnginePage(get_profile(), self)
        self.page.loadFinished.connect(self._loaded)

    def fetch(self, job_id, query):
        self.queue.append((job_id, query))
        self._next()

    def _next(self):
        if self.job is not None or not self.queue:
            return
        self.job = self.queue.pop(0)
        self._new_page()  # чистая страница для каждого запроса
        self.timer.start(self.TIMEOUT_MS)
        self.page.load(QUrl(SURF_SEARCH_URL + quote_plus(self.job[1])))

    def _loaded(self, ok):
        if self.job is None:
            return
        if not ok:
            self._finish({"error": "Не удалось загрузить источник результатов. Проверьте интернет."})
            return
        self.page.runJavaScript(EXTRACT_JS, self._extracted)

    def _extracted(self, raw):
        if self.job is None:
            return
        try:
            data = json.loads(raw)
        except Exception:  # noqa: BLE001
            self._finish({"error": "Не удалось разобрать ответ источника."})
            return
        if data.get("results"):
            self._finish({"results": data["results"]})
        elif data.get("blocked"):
            if not self._challenge:
                # Показываем проверку пользователю: после её прохождения страница сама
                # загрузит результаты, и мы заберём их автоматически.
                self._challenge = True
                self.timer.start(self.CHALLENGE_MS)
                self.challenge.emit(self.page)
        else:
            self._finish({"results": []})

    def _on_timeout(self):
        self._finish({"error": "Источник долго не отвечает. Попробуйте ещё раз или поищите в Google."})

    def abandon_challenge(self):
        """Пользователь закрыл окно проверки, не пройдя её."""
        if self._challenge and self.job is not None:
            self._finish({"error": "Проверка не пройдена. Нажмите «Пройти проверку», чтобы попробовать "
                                   "снова, или поищите в Google.", "blocked": True})

    def _finish(self, data):
        self.timer.stop()
        job, self.job = self.job, None
        if self._challenge:
            self._challenge = False
            self.challenge_over.emit()
        if job is not None:
            self.done.emit(job[0], data)
        self._next()


class CaptchaDialog(QDialog):
    """Окно, в котором пользователь проходит проверку «я не робот» от источника результатов."""

    def __init__(self, parent, page):
        super().__init__(parent)
        self.setWindowTitle("Проверка безопасности — surf search")
        self.resize(580, 720)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 14)
        lay.setSpacing(10)
        info = QLabel("Источник результатов просит подтвердить, что вы не робот. Пройдите проверку "
                      "ниже, и результаты появятся автоматически. Обычно это нужно редко.")
        info.setObjectName("muted")
        info.setWordWrap(True)
        lay.addWidget(info)
        self.view = QWebEngineView()
        self.view.setPage(page)
        lay.addWidget(self.view, 1)
        row = QHBoxLayout()
        row.addStretch(1)
        cancel = QPushButton("Отмена")
        cancel.clicked.connect(self.reject)
        row.addWidget(cancel)
        lay.addLayout(row)

    def release(self):
        # отвязываем скрытую страницу поиска от окна, чтобы она не удалилась вместе с ним
        try:
            self.view.setPage(QWebEnginePage(get_profile(), self.view))
        except RuntimeError:
            pass

    def done(self, result):
        self.release()
        super().done(result)


SEARCH_HTML = r"""
<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="utf-8">
<title>surf search</title>
<style>
  :root { --bg1:#12406b; --bg2:#0a1a33; --bg3:#060d1b; --panel:rgba(255,255,255,.07); --line:rgba(125,211,252,.22);
          --text:#e6f1ff; --muted:#8fb3d9; --link:#7dd3fc; --visited:#a5b4fc; --accent:#38bdf8; }
  body.winter { --bg1:#e2e5e9; --bg2:#cfd4da; --bg3:#bcc3cb; --panel:#e8ebef; --line:#b3bac3;
                --text:#1f2937; --muted:#5b6573; --link:#2f5f9f; --visited:#5a58a8; --accent:#3f66a8; }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  html { background: var(--bg3); }
  body { min-height: 100vh; font-family: "Segoe UI", Arial, sans-serif; color: var(--text);
         background: radial-gradient(1200px 600px at 50% -10%, var(--bg1) 0%, var(--bg2) 45%, var(--bg3) 100%) fixed; }
  header { display: flex; align-items: center; gap: 18px; padding: 18px 28px; position: sticky; top: 0;
           backdrop-filter: blur(10px); background: rgba(6,13,27,.35); border-bottom: 1px solid var(--line); }
  body.winter header { background: rgba(207,212,218,.7); }
  .logo { font-size: 34px; font-weight: 800; letter-spacing: -2px; text-decoration: none;
          background: linear-gradient(135deg, #67e8f9, #38bdf8 40%, #818cf8); -webkit-background-clip: text;
          background-clip: text; color: transparent; }
  body.winter .logo { background: linear-gradient(135deg, #2f7ea6, #3f66a8 50%, #5a58a8); -webkit-background-clip: text; background-clip: text; }
  form { flex: 1; max-width: 640px; position: relative; }
  input { width: 100%; padding: 12px 22px; font-size: 16px; color: var(--text); outline: none;
          background: var(--panel); border: 1px solid var(--line); border-radius: 999px; }
  input:focus { border-color: var(--accent); box-shadow: 0 0 0 4px rgba(56,189,248,.16); }
  .ai { border: none; cursor: pointer; border-radius: 999px; padding: 10px 16px; font-size: 14px; font-weight: 600;
        color: #fff; background: linear-gradient(135deg, #38bdf8, #6366f1); }
  body.winter .ai { background: linear-gradient(135deg, #2f7ea6, #5a58a8); }
  main { max-width: 760px; margin: 0 auto; padding: 22px 28px 60px; }
  .meta { color: var(--muted); font-size: 13px; margin-bottom: 18px; }
  .res { margin-bottom: 26px; }
  .site { display: flex; align-items: center; gap: 8px; font-size: 13px; color: var(--muted); margin-bottom: 3px; }
  .dot { width: 22px; height: 22px; border-radius: 50%; display: inline-flex; align-items: center; justify-content: center;
         background: var(--panel); border: 1px solid var(--line); font-size: 11px; font-weight: 700; color: var(--link); }
  .res a.t { font-size: 20px; line-height: 1.3; color: var(--link); text-decoration: none; }
  .res a.t:hover { text-decoration: underline; }
  .res a.t:visited { color: var(--visited); }
  .snip { margin-top: 4px; line-height: 1.55; color: var(--text); opacity: .86; font-size: 14.5px; }
  .state { text-align: center; padding: 60px 10px; color: var(--muted); }
  .state .big { font-size: 42px; margin-bottom: 8px; }
  .state a { color: var(--link); }
  .spin { width: 34px; height: 34px; margin: 0 auto 14px; border-radius: 50%;
          border: 3px solid var(--line); border-top-color: var(--accent); animation: sp 0.9s linear infinite; }
  @keyframes sp { to { transform: rotate(360deg); } }
  footer { margin-top: 10px; padding-top: 16px; border-top: 1px solid var(--line); color: var(--muted); font-size: 12.5px; }
  footer a { color: var(--link); }
</style>
</head>
<body>
<header>
  <a class="logo" href="surf://home" title="На главную">surf</a>
  <form id="f"><input id="q" autocomplete="off" placeholder="Искать в интернете…"></form>
  <button class="ai" id="aiBtn" title="Спросить ИИ">✨ ИИ</button>
</header>
<main id="main"><div class="state"><div class="spin"></div>Ищу…</div></main>
<script>
  var QUERY = __QUERY__;
  var WINTER = __WINTER__;
  var q = document.getElementById("q");
  var main = document.getElementById("main");
  document.body.classList.toggle("winter", WINTER);
  q.value = QUERY;
  document.title = QUERY + " — surf search";
  function go(path) { location.href = "surf://" + path + (path.indexOf("?") < 0 ? "?" : "&") + "t=" + Date.now(); }
  try {
    var nav = performance.getEntriesByType("navigation")[0];
    if (nav && nav.type === "back_forward") { document.title = "surf-fill:" + QUERY; }
  } catch (e) {}
  document.getElementById("f").addEventListener("submit", function (e) {
    e.preventDefault();
    var v = q.value.trim();
    if (v) go("search?q=" + encodeURIComponent(v));
  });
  document.getElementById("aiBtn").onclick = function () { go("ai?q=" + encodeURIComponent(QUERY)); };
  function googleUrl() { return "https://www.google.com/search?q=" + encodeURIComponent(QUERY); }
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; }
  function stateBox(icon, text, withGoogle) {
    main.innerHTML = "";
    var s = el("div", "state"); s.appendChild(el("div", "big", icon)); s.appendChild(el("div", "", text));
    if (withGoogle) { s.appendChild(el("br")); var a = el("a", "", "Искать в Google"); a.href = googleUrl(); s.appendChild(a); }
    main.appendChild(s);
  }
  function setResults(data) {
    if (data.error) {
      stateBox("⚠️", data.error, true);
      if (data.blocked) {
        var b = el("button", "ai", "Пройти проверку");
        b.style.marginTop = "18px";
        b.onclick = function () { go("search?q=" + encodeURIComponent(QUERY)); };
        main.firstChild.appendChild(b);
      }
      return;
    }
    var list = data.results || [];
    if (!list.length) { stateBox("🔍", "Ничего не найдено по запросу «" + QUERY + "».", true); return; }
    main.innerHTML = "";
    main.appendChild(el("div", "meta", "Найдено результатов: " + list.length + " · без рекламы"));
    list.forEach(function (r) {
      var host = ""; var path = "";
      try { var u = new URL(r.url); host = u.hostname.replace(/^www\./, ""); path = u.pathname === "/" ? "" : u.pathname; } catch (e) { host = r.url; }
      var box = el("div", "res");
      var site = el("div", "site");
      site.appendChild(el("span", "dot", (host.charAt(0) || "?").toUpperCase()));
      site.appendChild(el("span", "", host + (path.length > 40 ? path.slice(0, 40) + "…" : path)));
      box.appendChild(site);
      var a = el("a", "t", r.title || r.url); a.href = r.url; box.appendChild(a);
      if (r.snippet) box.appendChild(el("div", "snip", r.snippet));
      main.appendChild(box);
    });
    var f = el("footer", "", "Источник результатов: DuckDuckGo · ");
    var g = el("a", "", "Искать то же в Google"); g.href = googleUrl(); f.appendChild(g);
    main.appendChild(f);
  }
</script>
</body>
</html>
"""


def build_results_html(query, winter):
    literal = json.dumps(query, ensure_ascii=False).replace("</", "<\\/")
    literal = literal.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    html = SEARCH_HTML.replace("__QUERY__", literal)
    return html.replace("__WINTER__", "true" if winter else "false")


# ---------- Фон главной, часы ----------
BG_DIR = DATA_DIR / "backgrounds"
BG_URL_PREFIX = QUrl.fromLocalFile(str(BG_DIR) + os.sep).toString()

TIMEZONES = [
    ("", "Как в системе"),
    ("Europe/Kaliningrad", "Калининград"), ("Europe/Moscow", "Москва"), ("Europe/Samara", "Самара"),
    ("Asia/Yekaterinburg", "Екатеринбург"), ("Asia/Omsk", "Омск"), ("Asia/Krasnoyarsk", "Красноярск"),
    ("Asia/Irkutsk", "Иркутск"), ("Asia/Yakutsk", "Якутск"), ("Asia/Vladivostok", "Владивосток"),
    ("Asia/Magadan", "Магадан"), ("Asia/Kamchatka", "Камчатка"),
    ("Europe/Kyiv", "Киев"), ("Europe/Minsk", "Минск"), ("Europe/Amsterdam", "Амстердам"),
    ("Europe/London", "Лондон"), ("Europe/Berlin", "Берлин"), ("Europe/Paris", "Париж"),
    ("Europe/Madrid", "Мадрид"), ("Europe/Rome", "Рим"), ("Europe/Warsaw", "Варшава"),
    ("Europe/Istanbul", "Стамбул"), ("Asia/Tbilisi", "Тбилиси"), ("Asia/Yerevan", "Ереван"),
    ("Asia/Baku", "Баку"), ("Asia/Almaty", "Алматы"), ("Asia/Tashkent", "Ташкент"),
    ("Asia/Dubai", "Дубай"), ("Asia/Kolkata", "Дели"), ("Asia/Bangkok", "Бангкок"),
    ("Asia/Singapore", "Сингапур"), ("Asia/Shanghai", "Шанхай"), ("Asia/Tokyo", "Токио"),
    ("Asia/Seoul", "Сеул"), ("Australia/Sydney", "Сидней"), ("Pacific/Auckland", "Окленд"),
    ("America/New_York", "Нью-Йорк"), ("America/Chicago", "Чикаго"), ("America/Denver", "Денвер"),
    ("America/Los_Angeles", "Лос-Анджелес"), ("America/Toronto", "Торонто"),
    ("America/Mexico_City", "Мехико"), ("America/Sao_Paulo", "Сан-Паулу"),
    ("Africa/Cairo", "Каир"), ("Africa/Johannesburg", "Йоханнесбург"), ("UTC", "UTC"),
]

SCENES = [
    ("aurora", "Северное сияние", ("#020617", "#0f766e", "#7c3aed")),
    ("sunset", "Закат над морем", ("#1e1b4b", "#f97316", "#fde68a")),
    ("mountains", "Туманные горы", ("#7aa7d8", "#f2d6b8", "#2f5a82")),
    ("night", "Звёздная ночь", ("#01030b", "#0b1636", "#16284f")),
    ("forest", "Лесные светлячки", ("#0b1f2a", "#16384a", "#bef264")),
]

# ---------- Скрипты, которые внедряются во все страницы ----------
# Находит формы входа и сообщает о них браузеру (через консоль), а также ловит отправку пароля.
FORMS_JS = r"""
(function () {
  if (window.__surfForms) return;
  window.__surfForms = true;
  function send(kind, data) { try { console.log("__SURF__:" + kind + ":" + JSON.stringify(data)); } catch (e) {} }
  function visible(e) { return !!(e.offsetParent || (e.getClientRects && e.getClientRects().length)); }
  function pwFields() {
    return Array.prototype.filter.call(document.querySelectorAll("input[type=password]"), visible);
  }
  function userFor(form, pw) {
    var scope = form || document, user = null;
    Array.prototype.forEach.call(scope.querySelectorAll("input"), function (e) {
      var t = (e.type || "text").toLowerCase();
      if (["text", "email", "tel", ""].indexOf(t) >= 0 && visible(e) && (e.compareDocumentPosition(pw) & 4)) user = e;
    });
    return user;
  }
  var lastCount = -1;
  function announce() {
    var n = pwFields().length;
    if (n !== lastCount) { lastCount = n; if (n) send("forms", { count: n }); }
  }
  function capture(form) {
    var pw = form ? form.querySelector("input[type=password]") : null;
    if (!pw || !pw.value) return;
    var u = userFor(form, pw);
    send("login", { username: u ? u.value : "", password: pw.value });
  }
  document.addEventListener("submit", function (e) { capture(e.target); }, true);
  document.addEventListener("click", function (e) {
    var b = e.target && e.target.closest ? e.target.closest("button, input[type=submit]") : null;
    if (b && b.form && b.type !== "button") capture(b.form);
  }, true);
  var timer = null;
  function later() { clearTimeout(timer); timer = setTimeout(announce, 400); }
  later();
  try { new MutationObserver(later).observe(document.documentElement, { childList: true, subtree: true }); } catch (e) {}
})();
"""

# Помощник редактора кода (подключается по требованию)
EDITOR_JS = r"""
(function () {
  if (window.__surfEdit) return;
  function path(el) {
    var parts = [];
    while (el && el.nodeType === 1 && parts.length < 6) {
      var s = el.tagName.toLowerCase();
      if (el.id) { parts.unshift(s + "#" + el.id); break; }
      var c = (typeof el.className === "string") ? el.className.trim().split(/\s+/).slice(0, 2).filter(Boolean).join(".") : "";
      if (c) s += "." + c;
      var sib = el.parentElement ? Array.prototype.filter.call(el.parentElement.children, function (x) { return x.tagName === el.tagName; }) : [];
      if (sib.length > 1) s += ":nth-of-type(" + (sib.indexOf(el) + 1) + ")";
      parts.unshift(s);
      el = el.parentElement;
    }
    return parts.join(" > ");
  }
  function report(el) {
    window.__surfSel = el;
    var whole = (el.tagName === "BODY" || el.tagName === "HTML");
    var html = whole ? el.innerHTML : el.outerHTML;
    console.log("__SURF__:pick:" + JSON.stringify({ path: path(el), tag: el.tagName, whole: whole, html: html.slice(0, 300000) }));
  }
  var box = null;
  function mm(e) {
    var el = document.elementFromPoint(e.clientX, e.clientY);
    if (!el || el === box || !box) return;
    var r = el.getBoundingClientRect();
    box.style.cssText = "position:fixed;pointer-events:none;z-index:2147483647;border:2px solid #38bdf8;background:rgba(56,189,248,.18);left:" +
      r.left + "px;top:" + r.top + "px;width:" + r.width + "px;height:" + r.height + "px";
  }
  function stop() {
    if (box) { box.remove(); box = null; }
    document.removeEventListener("mousemove", mm, true);
    document.removeEventListener("click", cl, true);
    document.documentElement.style.cursor = "";
  }
  function cl(e) {
    e.preventDefault(); e.stopPropagation();
    var el = document.elementFromPoint(e.clientX, e.clientY);
    stop();
    if (el) report(el);
  }
  window.__surfEdit = {
    pick: function () {
      stop();
      box = document.createElement("div");
      document.documentElement.appendChild(box);
      document.documentElement.style.cursor = "crosshair";
      document.addEventListener("mousemove", mm, true);
      document.addEventListener("click", cl, true);
      return "ok";
    },
    cancel: stop,
    at: function (x, y) { var el = document.elementFromPoint(x, y); if (el) { report(el); return "ok"; } return "none"; },
    page: function () { report(document.body); return "ok"; },
    applyHtml: function (html) {
      var el = window.__surfSel;
      if (!el) return "Сначала выберите элемент на странице";
      if (el.tagName === "BODY" || el.tagName === "HTML") { el.innerHTML = html; return "ok"; }
      var t = document.createElement("template");
      t.innerHTML = html.trim();
      var n = t.content.firstElementChild;
      if (!n) return "Пустой HTML";
      el.replaceWith(n);
      window.__surfSel = n;
      return "ok";
    },
    setCss: function (css) {
      try {
        if (!window.__surfSheet) {
          window.__surfSheet = new CSSStyleSheet();
          document.adoptedStyleSheets = document.adoptedStyleSheets.concat([window.__surfSheet]);
        }
        window.__surfSheet.replaceSync(css);
      } catch (e) {
        var s = document.getElementById("__surf_css");
        if (!s) { s = document.createElement("style"); s.id = "__surf_css"; document.documentElement.appendChild(s); }
        s.textContent = css;
      }
      return "ok";
    }
  };
})();
"""


# ---------- Менеджер паролей: зашифрованное хранилище ----------
VAULT_FILE = DATA_DIR / "vault.json"
VAULT_AAD = b"surf-vault-v1"
CRYPTO_HELP = (
    "Для менеджера паролей нужна библиотека шифрования. Если вы запускаете surf из Python, "
    "выполните: pip install cryptography. Если пользуетесь установленным surf.exe, один раз "
    "пересоберите программу (build.bat, затем install.bat): в новом build.bat это уже учтено."
)


def norm_host(host):
    host = (host or "").strip().lower()
    return host[4:] if host.startswith("www.") else host


def generate_password(length=20, symbols=True):
    import secrets
    import string
    pool = string.ascii_letters + string.digits + ("!@#$%^&*()-_=+[]{}?" if symbols else "")
    while True:
        pwd = "".join(secrets.choice(pool) for _ in range(max(8, length)))
        ok = any(c.islower() for c in pwd) and any(c.isupper() for c in pwd) and any(c.isdigit() for c in pwd)
        if ok and (not symbols or any(not c.isalnum() for c in pwd)):
            return pwd


def password_strength(pwd):
    """Грубая оценка надёжности пароля: (баллы 0-3, подпись)."""
    import math
    pool = 0
    if any(c.islower() for c in pwd):
        pool += 26
    if any(c.isupper() for c in pwd):
        pool += 26
    if any(c.isdigit() for c in pwd):
        pool += 10
    if any(not c.isalnum() for c in pwd):
        pool += 32
    bits = len(pwd) * math.log2(pool) if pool else 0
    if bits < 40:
        return 0, "слабый"
    if bits < 60:
        return 1, "средний"
    if bits < 80:
        return 2, "хороший"
    return 3, "отличный"


class Vault(QObject):
    """Локальное хранилище паролей: AES-256-GCM, ключ из мастер-пароля через scrypt."""

    locked = pyqtSignal()

    def __init__(self, parent=None, path=None):
        super().__init__(parent)
        self.path = Path(path or VAULT_FILE)
        self.key = None
        self.salt = None
        self.params = (2 ** 15, 8, 1)
        self.entries = []
        self.last_activity = time.monotonic()

    @staticmethod
    def available():
        try:
            import cryptography.hazmat.primitives.ciphers.aead  # noqa: F401
            import cryptography.hazmat.primitives.kdf.scrypt  # noqa: F401
            return True
        except Exception:  # noqa: BLE001
            return False

    def exists(self):
        return self.path.exists()

    def is_unlocked(self):
        return self.key is not None

    def touch(self):
        self.last_activity = time.monotonic()

    @staticmethod
    def _derive(password, salt, params):
        from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
        n, r, p = params
        return Scrypt(salt=salt, length=32, n=n, r=r, p=p).derive(password.encode("utf-8"))

    def create(self, password):
        self.salt = os.urandom(16)
        self.key = self._derive(password, self.salt, self.params)
        self.entries = []
        self._write()
        self.touch()

    def unlock(self, password):
        import base64
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        try:
            doc = json.loads(self.path.read_text(encoding="utf-8"))
            salt = base64.b64decode(doc["salt"])
            params = (int(doc["n"]), int(doc["r"]), int(doc["p"]))
            key = self._derive(password, salt, params)
            raw = AESGCM(key).decrypt(base64.b64decode(doc["nonce"]), base64.b64decode(doc["data"]), VAULT_AAD)
            entries = json.loads(raw.decode("utf-8"))
        except Exception:  # noqa: BLE001  (неверный пароль, повреждённый файл)
            return False
        self.salt, self.params, self.key, self.entries = salt, params, key, entries
        self.touch()
        return True

    def lock(self):
        was = self.is_unlocked()
        self.key = None
        self.entries = []
        if was:
            self.locked.emit()

    def _write(self):
        import base64
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        nonce = os.urandom(12)
        blob = json.dumps(self.entries, ensure_ascii=False).encode("utf-8")
        doc = {
            "v": 1, "kdf": "scrypt", "n": self.params[0], "r": self.params[1], "p": self.params[2],
            "salt": base64.b64encode(self.salt).decode("ascii"),
            "nonce": base64.b64encode(nonce).decode("ascii"),
            "data": base64.b64encode(AESGCM(self.key).encrypt(nonce, blob, VAULT_AAD)).decode("ascii"),
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(doc), encoding="utf-8")
        os.replace(tmp, self.path)

    def find(self, host):
        host = norm_host(host)
        return [e for e in self.entries if norm_host(e.get("host")) == host]

    def add(self, host, username, password, note=""):
        entry = {"id": os.urandom(6).hex(), "host": norm_host(host), "username": username,
                 "password": password, "note": note, "updated": int(time.time())}
        self.entries.append(entry)
        self._write()
        self.touch()
        return entry

    def update(self, entry_id, **fields):
        for e in self.entries:
            if e["id"] == entry_id:
                e.update(fields)
                if "host" in fields:
                    e["host"] = norm_host(fields["host"])
                e["updated"] = int(time.time())
        self._write()
        self.touch()

    def delete(self, entry_id):
        self.entries = [e for e in self.entries if e["id"] != entry_id]
        self._write()
        self.touch()

    def change_master(self, old, new):
        import hmac
        if not self.is_unlocked() or not hmac.compare_digest(self._derive(old, self.salt, self.params), self.key):
            return False
        self.salt = os.urandom(16)
        self.key = self._derive(new, self.salt, self.params)
        self._write()
        return True

    def check_autolock(self, minutes):
        if self.is_unlocked() and minutes > 0 and time.monotonic() - self.last_activity > minutes * 60:
            self.lock()

    def destroy(self):
        self.lock()
        try:
            self.path.unlink()
        except OSError:
            pass


# ---------- Полоса уведомлений над страницей ----------
class NoticeBar(QFrame):
    """Тонкая полоса: «Сохранить пароль?», «Сайт просит доступ к камере» и т. п."""

    def __init__(self):
        super().__init__()
        self.setObjectName("notice")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 8, 12, 8)
        lay.setSpacing(10)
        self.icon = QLabel("")
        self.text = QLabel("")
        self.text.setObjectName("noticeText")
        lay.addWidget(self.icon)
        lay.addWidget(self.text, 1)
        self.btn_box = QHBoxLayout()
        self.btn_box.setSpacing(8)
        lay.addLayout(self.btn_box)
        self.close_btn = QToolButton()
        self.close_btn.setObjectName("tabClose")
        self.close_btn.setText("✕")
        self.close_btn.setFixedSize(24, 24)
        lay.addWidget(self.close_btn)
        self.hide()

    def show_notice(self, icon, text, buttons, on_close):
        while self.btn_box.count():
            w = self.btn_box.takeAt(0).widget()
            if w:
                w.deleteLater()
        self.icon.setText(icon)
        self.text.setText(text)
        for label, callback, primary in buttons:
            b = QPushButton(label)
            if primary:
                b.setObjectName("primary")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, cb=callback: cb())
            self.btn_box.addWidget(b)
        try:
            self.close_btn.clicked.disconnect()
        except TypeError:
            pass
        self.close_btn.clicked.connect(on_close)
        self.show()


# ---------- Окна менеджера паролей ----------
class VaultUnlockDialog(QDialog):
    """Создание мастер-пароля или ввод существующего."""

    def __init__(self, parent, vault):
        super().__init__(parent)
        self.vault = vault
        self.creating = not vault.exists()
        self.setWindowTitle("Мастер-пароль")
        self.setModal(True)
        self.setFixedWidth(440)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 22, 26, 20)
        lay.setSpacing(10)
        title = QLabel("🔑  " + ("Создайте мастер-пароль" if self.creating else "Менеджер паролей"))
        title.setObjectName("dlgTitle")
        lay.addWidget(title)
        desc = QLabel(
            "Мастер-пароль защищает все ваши пароли. Он нигде не хранится: если вы его забудете, "
            "восстановить данные будет нельзя." if self.creating
            else "Введите мастер-пароль, чтобы открыть хранилище.")
        desc.setObjectName("muted")
        desc.setWordWrap(True)
        lay.addWidget(desc)

        self.pw = QLineEdit()
        self.pw.setEchoMode(QLineEdit.EchoMode.Password)
        self.pw.setPlaceholderText("Мастер-пароль")
        lay.addWidget(self.pw)
        self.pw2 = QLineEdit()
        self.pw2.setEchoMode(QLineEdit.EchoMode.Password)
        self.pw2.setPlaceholderText("Повторите мастер-пароль")
        self.strength = QLabel("")
        self.strength.setObjectName("muted")
        if self.creating:
            lay.addWidget(self.pw2)
            lay.addWidget(self.strength)
            self.pw.textChanged.connect(self._on_text)
        self.error = QLabel("")
        self.error.setStyleSheet("color: #f87171;")
        self.error.setWordWrap(True)
        lay.addWidget(self.error)

        row = QHBoxLayout()
        cancel = QPushButton("Отмена")
        cancel.clicked.connect(self.reject)
        self.ok = QPushButton("Создать" if self.creating else "Открыть")
        self.ok.setObjectName("primary")
        self.ok.setDefault(True)
        self.ok.clicked.connect(self._submit)
        row.addStretch(1)
        row.addWidget(cancel)
        row.addWidget(self.ok)
        lay.addLayout(row)
        self.pw.returnPressed.connect(self._submit)
        self.pw2.returnPressed.connect(self._submit)

    def _on_text(self, text):
        score, label = password_strength(text)
        self.strength.setText("Надёжность: %s" % label if text else "")

    def _submit(self):
        pwd = self.pw.text()
        if self.creating:
            if len(pwd) < 8:
                self.error.setText("Мастер-пароль должен быть не короче 8 символов.")
                return
            if pwd != self.pw2.text():
                self.error.setText("Пароли не совпадают.")
                return
            self.vault.create(pwd)
            self.accept()
        else:
            if self.vault.unlock(pwd):
                self.accept()
            else:
                self.error.setText("Неверный мастер-пароль.")
                self.pw.selectAll()


class EntryDialog(QDialog):
    """Добавление или изменение записи с паролем."""

    def __init__(self, parent, entry=None, host=""):
        super().__init__(parent)
        entry = entry or {}
        self.setWindowTitle("Запись")
        self.setModal(True)
        self.setFixedWidth(440)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 22, 26, 20)
        lay.setSpacing(8)
        title = QLabel("Запись пароля")
        title.setObjectName("dlgTitle")
        lay.addWidget(title)

        def field(label, widget):
            lab = QLabel(label)
            lab.setObjectName("muted")
            lay.addWidget(lab)
            lay.addWidget(widget)
            return widget

        self.host = field("Сайт (например, example.com)", QLineEdit(entry.get("host", host)))
        self.user = field("Логин", QLineEdit(entry.get("username", "")))
        pw_row = QHBoxLayout()
        self.pw = QLineEdit(entry.get("password", ""))
        self.pw.setEchoMode(QLineEdit.EchoMode.Password)
        show = QPushButton("👁")
        show.setCheckable(True)
        show.setFixedWidth(44)
        show.toggled.connect(lambda on: self.pw.setEchoMode(
            QLineEdit.EchoMode.Normal if on else QLineEdit.EchoMode.Password))
        gen = QPushButton("Сгенерировать")
        gen.clicked.connect(self._generate)
        pw_row.addWidget(self.pw, 1)
        pw_row.addWidget(show)
        pw_row.addWidget(gen)
        lab = QLabel("Пароль")
        lab.setObjectName("muted")
        lay.addWidget(lab)
        lay.addLayout(pw_row)
        self.strength = QLabel("")
        self.strength.setObjectName("muted")
        lay.addWidget(self.strength)
        self.pw.textChanged.connect(self._on_pw)
        self._on_pw(self.pw.text())
        self.note = field("Заметка (необязательно)", QLineEdit(entry.get("note", "")))
        self.error = QLabel("")
        self.error.setStyleSheet("color: #f87171;")
        lay.addWidget(self.error)

        row = QHBoxLayout()
        cancel = QPushButton("Отмена")
        cancel.clicked.connect(self.reject)
        ok = QPushButton("Сохранить")
        ok.setObjectName("primary")
        ok.clicked.connect(self._submit)
        row.addStretch(1)
        row.addWidget(cancel)
        row.addWidget(ok)
        lay.addLayout(row)

    def _generate(self):
        self.pw.setText(generate_password(20, True))
        self.pw.setEchoMode(QLineEdit.EchoMode.Normal)

    def _on_pw(self, text):
        self.strength.setText("Надёжность: %s" % password_strength(text)[1] if text else "")

    def _submit(self):
        if not self.host.text().strip() or not self.pw.text():
            self.error.setText("Укажите сайт и пароль.")
            return
        self.accept()

    def values(self):
        return {"host": self.host.text().strip(), "username": self.user.text().strip(),
                "password": self.pw.text(), "note": self.note.text().strip()}


class VaultManagerDialog(QDialog):
    """Список сохранённых паролей."""

    def __init__(self, parent, vault, copy_secret):
        super().__init__(parent)
        self.vault = vault
        self.copy_secret = copy_secret
        self.setWindowTitle("Менеджер паролей")
        self.resize(640, 520)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 22, 24, 18)
        lay.setSpacing(10)
        title = QLabel("🔑  Менеджер паролей")
        title.setObjectName("dlgTitle")
        lay.addWidget(title)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Поиск по сайту или логину")
        self.search.textChanged.connect(self.refresh)
        lay.addWidget(self.search)
        self.list = QListWidget()
        self.list.setObjectName("plain")
        self.list.itemSelectionChanged.connect(self._on_select)
        self.list.itemDoubleClicked.connect(lambda _i: self.edit())
        lay.addWidget(self.list, 1)
        self.details = QLabel("")
        self.details.setObjectName("muted")
        self.details.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(self.details)

        row = QHBoxLayout()
        self.btns = {}
        for key, label, fn in [("add", "Добавить", self.add), ("edit", "Изменить", self.edit),
                               ("del", "Удалить", self.delete), ("cu", "Копировать логин", self.copy_user),
                               ("cp", "Копировать пароль", self.copy_pass), ("show", "Показать пароль", self.toggle)]:
            b = QPushButton(label)
            b.clicked.connect(fn)
            self.btns[key] = b
            row.addWidget(b)
        lay.addLayout(row)

        bottom = QHBoxLayout()
        lock = QPushButton("Заблокировать")
        lock.clicked.connect(self._lock)
        chg = QPushButton("Сменить мастер-пароль…")
        chg.clicked.connect(self.change_master)
        close = QPushButton("Закрыть")
        close.setObjectName("primary")
        close.clicked.connect(self.accept)
        bottom.addWidget(lock)
        bottom.addWidget(chg)
        bottom.addStretch(1)
        bottom.addWidget(close)
        lay.addLayout(bottom)
        self._shown = False
        self.refresh()

    def _selected(self):
        items = self.list.selectedItems()
        if not items:
            return None
        eid = items[0].data(Qt.ItemDataRole.UserRole)
        return next((e for e in self.vault.entries if e["id"] == eid), None)

    def refresh(self):
        q = self.search.text().strip().lower()
        self.list.clear()
        for e in sorted(self.vault.entries, key=lambda x: (x["host"], x.get("username", ""))):
            text = "%s — %s" % (e["host"], e.get("username") or "(без логина)")
            if q and q not in text.lower():
                continue
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, e["id"])
            self.list.addItem(item)
        self._on_select()

    def _on_select(self):
        e = self._selected()
        self._shown = False
        for k in ("edit", "del", "cu", "cp", "show"):
            self.btns[k].setEnabled(e is not None)
        self.btns["show"].setText("Показать пароль")
        if e is None:
            self.details.setText("Записей: %d" % len(self.vault.entries))
        else:
            self.details.setText("Сайт: %s\nЛогин: %s\nПароль: ••••••••%s" % (
                e["host"], e.get("username", ""), ("\nЗаметка: " + e["note"]) if e.get("note") else ""))

    def toggle(self):
        e = self._selected()
        if not e:
            return
        self._shown = not self._shown
        self.btns["show"].setText("Скрыть пароль" if self._shown else "Показать пароль")
        self.details.setText("Сайт: %s\nЛогин: %s\nПароль: %s%s" % (
            e["host"], e.get("username", ""), e["password"] if self._shown else "••••••••",
            ("\nЗаметка: " + e["note"]) if e.get("note") else ""))

    def add(self):
        dlg = EntryDialog(self)
        if dlg.exec():
            v = dlg.values()
            self.vault.add(v["host"], v["username"], v["password"], v["note"])
            self.refresh()

    def edit(self):
        e = self._selected()
        if not e:
            return
        dlg = EntryDialog(self, e)
        if dlg.exec():
            self.vault.update(e["id"], **dlg.values())
            self.refresh()

    def delete(self):
        e = self._selected()
        if e and QMessageBox.question(
                self, "Удалить запись", "Удалить пароль для %s?" % e["host"]) == QMessageBox.StandardButton.Yes:
            self.vault.delete(e["id"])
            self.refresh()

    def copy_user(self):
        e = self._selected()
        if e:
            QApplication.clipboard().setText(e.get("username", ""))

    def copy_pass(self):
        e = self._selected()
        if e:
            self.copy_secret(e["password"])
            self.details.setText("Пароль скопирован. Буфер обмена очистится через 30 секунд.")

    def _lock(self):
        self.vault.lock()
        self.accept()

    def change_master(self):
        old, ok = QInputDialog.getText(self, "Мастер-пароль", "Текущий мастер-пароль:", QLineEdit.EchoMode.Password)
        if not ok:
            return
        new, ok = QInputDialog.getText(self, "Мастер-пароль", "Новый мастер-пароль (не короче 8 символов):",
                                       QLineEdit.EchoMode.Password)
        if not ok:
            return
        if len(new) < 8:
            QMessageBox.warning(self, "Мастер-пароль", "Новый пароль слишком короткий.")
        elif not self.vault.change_master(old, new):
            QMessageBox.warning(self, "Мастер-пароль", "Текущий мастер-пароль неверный.")
        else:
            QMessageBox.information(self, "Мастер-пароль", "Мастер-пароль изменён.")


FILL_JS = r"""
(function (u, p) {
  function setVal(el, v) {
    var d = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value");
    d.set.call(el, v);
    el.dispatchEvent(new Event("input", { bubbles: true }));
    el.dispatchEvent(new Event("change", { bubbles: true }));
  }
  function vis(e) { return !!(e.offsetParent || (e.getClientRects && e.getClientRects().length)); }
  var pws = Array.prototype.filter.call(document.querySelectorAll("input[type=password]"), vis);
  if (!pws.length) return "nofield";
  var pw = pws[0], scope = pw.form || document, user = null;
  Array.prototype.forEach.call(scope.querySelectorAll("input"), function (e) {
    var t = (e.type || "text").toLowerCase();
    if (["text", "email", "tel", ""].indexOf(t) >= 0 && vis(e) && (e.compareDocumentPosition(pw) & 4)) user = e;
  });
  if (user && u) setVal(user, u);
  setVal(pw, p);
  return "ok";
})(%s, %s)
"""


# ---------- Значки для адресной строки ----------
def lock_icon(color="#9fc4ee"):
    pix = QPixmap(64, 64)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor(color), 6)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    path = QPainterPath()
    path.moveTo(20, 28)
    path.lineTo(20, 20)
    path.arcTo(20, 6, 24, 28, 180, -180)
    path.lineTo(44, 28)
    p.drawPath(path)
    p.setBrush(QColor(color))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawRoundedRect(14, 28, 36, 28, 7, 7)
    p.end()
    return QIcon(pix)


def spark_icon(on):
    """Значок «✨»: серый, когда режим ИИ выключен, и цветной, когда включён."""
    pix = QPixmap(64, 64)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    if on:
        g = QLinearGradient(0, 0, 64, 64)
        g.setColorAt(0, QColor("#38bdf8"))
        g.setColorAt(1, QColor("#a855f7"))
        p.setBrush(g)
    else:
        p.setBrush(QColor("#6f8db8"))
    p.setPen(Qt.PenStyle.NoPen)

    def star(cx, cy, r):
        path = QPainterPath()
        path.moveTo(cx, cy - r)
        path.quadTo(cx, cy, cx + r, cy)
        path.quadTo(cx, cy, cx, cy + r)
        path.quadTo(cx, cy, cx - r, cy)
        path.quadTo(cx, cy, cx, cy - r)
        p.drawPath(path)

    star(28, 34, 24)
    star(50, 14, 10)
    star(50, 52, 8)
    p.end()
    return QIcon(pix)


# ---------- Редактор кода ----------
class Highlighter(QSyntaxHighlighter):
    """Простая подсветка синтаксиса для HTML, CSS и JavaScript."""

    def __init__(self, doc, mode):
        super().__init__(doc)

        def fmt(color, italic=False):
            f = QTextCharFormat()
            f.setForeground(QColor(color))
            f.setFontItalic(italic)
            return f

        c = re.compile
        if mode == "html":
            self.rules = [
                (c(r"</?[A-Za-z][A-Za-z0-9-]*|/?>"), fmt("#7dd3fc")),
                (c(r"[A-Za-z-:@]+(?==)"), fmt("#fbbf24")),
                (c(r"\"[^\"]*\"|'[^']*'"), fmt("#86efac")),
                (c(r"<!--.*?-->"), fmt("#64748b", True)),
            ]
        elif mode == "css":
            self.rules = [
                (c(r"[.#]?[A-Za-z][\w-]*(?=\s*[{,])"), fmt("#7dd3fc")),
                (c(r"[A-Za-z-]+(?=\s*:)"), fmt("#fbbf24")),
                (c(r"#[0-9a-fA-F]{3,8}\b|\b\d+(\.\d+)?(px|em|rem|%|vh|vw|s|ms|deg)?\b"), fmt("#f9a8d4")),
                (c(r"\"[^\"]*\"|'[^']*'"), fmt("#86efac")),
                (c(r"/\*.*?\*/"), fmt("#64748b", True)),
            ]
        else:
            kw = ("var let const function return if else for while do switch case break continue new this "
                  "class extends import export from try catch finally throw typeof instanceof in of null "
                  "undefined true false async await document window console")
            self.rules = [
                (c(r"\b(" + kw.replace(" ", "|") + r")\b"), fmt("#c084fc")),
                (c(r"\b\d+(\.\d+)?\b"), fmt("#f9a8d4")),
                (c(r"\"[^\"]*\"|'[^']*'|`[^`]*`"), fmt("#86efac")),
                (c(r"//[^\n]*"), fmt("#64748b", True)),
            ]

    def highlightBlock(self, text):
        for rx, f in self.rules:
            for m in rx.finditer(text):
                self.setFormat(m.start(), m.end() - m.start(), f)


class LineNumberArea(QWidget):
    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor

    def sizeHint(self):
        return QSize(self.editor.line_number_width(), 0)

    def paintEvent(self, event):
        self.editor.paint_line_numbers(event)


class CodeEdit(QPlainTextEdit):
    """Текстовый редактор для кода: моноширинный шрифт, номера строк, подсветка, Tab = 2 пробела."""

    applyRequested = pyqtSignal()

    def __init__(self, mode):
        super().__init__()
        font = QFont("Consolas")
        font.setStyleHint(QFont.StyleHint.Monospace)
        font.setPointSize(10)
        self.setFont(font)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.setTabStopDistance(2 * self.fontMetrics().horizontalAdvance(" "))
        self.area = LineNumberArea(self)
        self.blockCountChanged.connect(self._update_margin)
        self.updateRequest.connect(self._update_area)
        self._update_margin()
        self.highlighter = Highlighter(self.document(), mode)

    def line_number_width(self):
        digits = max(3, len(str(max(1, self.blockCount()))))
        return 14 + self.fontMetrics().horizontalAdvance("9") * digits

    def _update_margin(self):
        self.setViewportMargins(self.line_number_width(), 0, 0, 0)

    def _update_area(self, rect, dy):
        if dy:
            self.area.scroll(0, dy)
        else:
            self.area.update(0, rect.y(), self.area.width(), rect.height())
        if rect.contains(self.viewport().rect()):
            self._update_margin()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        cr = self.contentsRect()
        self.area.setGeometry(QRect(cr.left(), cr.top(), self.line_number_width(), cr.height()))

    def paint_line_numbers(self, event):
        painter = QPainter(self.area)
        painter.fillRect(event.rect(), QColor("#0b1730"))
        block = self.firstVisibleBlock()
        number = block.blockNumber()
        top = round(self.blockBoundingGeometry(block).translated(self.contentOffset()).top())
        bottom = top + round(self.blockBoundingRect(block).height())
        painter.setPen(QColor("#4b6a96"))
        while block.isValid() and top <= event.rect().bottom():
            if block.isVisible() and bottom >= event.rect().top():
                painter.drawText(0, top, self.area.width() - 8, self.fontMetrics().height(),
                                 Qt.AlignmentFlag.AlignRight, str(number + 1))
            block = block.next()
            top = bottom
            bottom = top + round(self.blockBoundingRect(block).height())
            number += 1

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Tab and not event.modifiers():
            self.insertPlainText("  ")
            return
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and \
                event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.applyRequested.emit()
            return
        super().keyPressEvent(event)


def js_literal(value):
    text = json.dumps(value, ensure_ascii=False)
    return text.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


class EditorPanel(QWidget):
    """Редактор кода страницы. Все изменения временные: после перезагрузки страницы они пропадают."""

    def __init__(self, browser):
        super().__init__()
        self.browser = browser
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 10)
        lay.setSpacing(8)

        top = QHBoxLayout()
        top.setSpacing(8)
        self.pick_btn = QPushButton("⌖ Выбрать элемент")
        self.pick_btn.clicked.connect(self.pick)
        self.page_btn = QPushButton("Вся страница")
        self.page_btn.clicked.connect(self.pick_page)
        self.apply_btn = QPushButton("Применить  Ctrl+Enter")
        self.apply_btn.setObjectName("primary")
        self.apply_btn.clicked.connect(self.apply)
        self.reset_btn = QPushButton("↻ Сбросить (перезагрузить)")
        self.reset_btn.clicked.connect(self.reset)
        self.dev_btn = QPushButton("DevTools")
        self.dev_btn.clicked.connect(browser.open_devtools)
        for b in (self.pick_btn, self.page_btn, self.apply_btn, self.reset_btn, self.dev_btn):
            top.addWidget(b)
        top.addStretch(1)
        self.path = QLabel("Элемент не выбран")
        self.path.setObjectName("muted")
        top.addWidget(self.path)
        lay.addLayout(top)

        self.tabs = QTabWidget()
        self.html = CodeEdit("html")
        self.css = CodeEdit("css")
        self.js = CodeEdit("js")
        self.html.setPlaceholderText("Нажмите «Выбрать элемент» и кликните по нужному месту страницы")
        self.css.setPlaceholderText("/* Стили применяются к странице сразу */\nbody { background: #111; }")
        self.js.setPlaceholderText("// Код выполнится на странице: document.title = 'Привет'")
        self.tabs.addTab(self.html, "HTML")
        self.tabs.addTab(self.css, "CSS")
        self.tabs.addTab(self.js, "JavaScript")
        for edit in (self.html, self.css, self.js):
            edit.applyRequested.connect(self.apply)
        lay.addWidget(self.tabs, 1)

        opts = QHBoxLayout()
        self.auto = QCheckBox("Автоприменение CSS")
        self.auto.setChecked(True)
        opts.addWidget(self.auto)
        opts.addStretch(1)
        clear = QPushButton("Очистить консоль")
        clear.clicked.connect(lambda: self.out.clear())
        opts.addWidget(clear)
        lay.addLayout(opts)

        self.out = QPlainTextEdit()
        self.out.setReadOnly(True)
        self.out.setMaximumHeight(96)
        self.out.setPlaceholderText("Здесь появятся результаты JavaScript и сообщения консоли страницы")
        lay.addWidget(self.out)
        self.status = QLabel("⚠ Изменения временные: они пропадут после перезагрузки страницы.")
        self.status.setObjectName("muted")
        lay.addWidget(self.status)

        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._apply_css)
        self.css.textChanged.connect(lambda: self.auto.isChecked() and self.timer.start(350))

    def _run(self, call, callback=None):
        view = self.browser.current_view()
        view.page().runJavaScript(EDITOR_JS + "\n" + call, callback or (lambda _r: None))

    def pick(self):
        self._run("__surfEdit.pick()")
        self.status.setText("Кликните по элементу на странице…")

    def pick_page(self):
        self._run("__surfEdit.page()")

    def select_at(self, x, y):
        self._run("__surfEdit.at(%d, %d)" % (x, y))

    def on_pick(self, data):
        self.path.setText(data.get("path", ""))
        self.html.setPlainText(data.get("html", ""))
        self.tabs.setCurrentIndex(0)
        self.status.setText("Выбран <%s>. Измените код и нажмите «Применить» (изменения временные)."
                            % data.get("tag", "").lower())

    def apply(self):
        i = self.tabs.currentIndex()
        if i == 0:
            self._run("__surfEdit.applyHtml(%s)" % js_literal(self.html.toPlainText()),
                      lambda r: self.status.setText(
                          "HTML применён. Изменение временное." if r == "ok" else str(r)))
        elif i == 1:
            self._apply_css()
        else:
            self._run_js()

    def _apply_css(self):
        self._run("__surfEdit.setCss(%s)" % js_literal(self.css.toPlainText()),
                  lambda r: self.status.setText("CSS применён. Он исчезнет после перезагрузки страницы."))

    def _run_js(self):
        code = self.js.toPlainText()
        if not code.strip():
            return

        def done(result):
            if result is None:
                text = "→ (нет значения)"
            elif isinstance(result, (dict, list)):
                text = "→ " + json.dumps(result, ensure_ascii=False, indent=2)
            else:
                text = "→ %s" % (result,)
            self.out.appendPlainText(text)
            self.status.setText("JavaScript выполнен. Изменения временные.")

        self.browser.current_view().page().runJavaScript(code, done)

    def reset(self):
        self.browser.current_view().reload()

    def on_page_reset(self):
        self.path.setText("Элемент не выбран")
        self.status.setText("Страница перезагружена: все изменения сброшены. "
                            "Нажмите «Применить», чтобы применить код заново.")

    def append_console(self, message, line):
        self.out.appendPlainText("console: %s" % message if not line else "console (строка %d): %s" % (line, message))


# ---------- Разрешения сайтов ----------
def perm_info(ptype):
    PT = QWebEnginePermission.PermissionType
    table = {
        PT.MediaAudioCapture: ("🎤", "Микрофон"),
        PT.MediaVideoCapture: ("📷", "Камера"),
        PT.MediaAudioVideoCapture: ("📷", "Камера и микрофон"),
        PT.DesktopVideoCapture: ("🖥", "Показ экрана"),
        PT.DesktopAudioVideoCapture: ("🖥", "Показ экрана со звуком"),
        PT.Geolocation: ("📍", "Местоположение"),
        PT.Notifications: ("🔔", "Уведомления"),
        PT.ClipboardReadWrite: ("📋", "Буфер обмена"),
        PT.MouseLock: ("🖱", "Захват курсора"),
        PT.LocalFontsAccess: ("🔤", "Локальные шрифты"),
    }
    return table.get(ptype, ("❓", "Другое разрешение"))


def make_state_combo(perm, on_change=None):
    combo = QComboBox()
    combo.addItem("Спрашивать", 0)
    combo.addItem("Разрешено", 1)
    combo.addItem("Заблокировано", 2)
    S = QWebEnginePermission.State
    combo.setCurrentIndex({S.Granted: 1, S.Denied: 2}.get(perm.state(), 0))

    def changed(_i):
        idx = combo.currentData()
        if idx == 1:
            perm.grant()
        elif idx == 2:
            perm.deny()
        else:
            perm.reset()
        if on_change:
            on_change()

    combo.currentIndexChanged.connect(changed)
    return combo


class PermissionsPanel(QWidget):
    """Все разрешения, выданные сайтам: камера, микрофон, геолокация и т. д."""

    def __init__(self, browser):
        super().__init__()
        self.browser = browser
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        if QWebEnginePermission is None:
            lab = QLabel("Эта версия Qt не поддерживает управление разрешениями. "
                         "Обновите PyQt6-WebEngine: pip install -U PyQt6-WebEngine")
            lab.setWordWrap(True)
            lab.setObjectName("muted")
            lay.addWidget(lab)
            self.tree = None
            return
        hint = QLabel("Здесь видно, каким сайтам вы разрешили или запретили доступ. "
                      "Сайты, которых нет в списке, будут спрашивать разрешение сами.")
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        self.tree = QTreeWidget()
        self.tree.setObjectName("plain")
        self.tree.setHeaderLabels(["Сайт и разрешение", "Состояние"])
        self.tree.setColumnWidth(0, 330)
        self.tree.setMinimumHeight(240)
        lay.addWidget(self.tree)
        row = QHBoxLayout()
        refresh = QPushButton("Обновить")
        refresh.clicked.connect(self.reload)
        reset_all = QPushButton("Сбросить все")
        reset_all.clicked.connect(self.reset_all)
        row.addWidget(refresh)
        row.addWidget(reset_all)
        row.addStretch(1)
        lay.addLayout(row)
        self._perms = []
        self.reload()

    def reload(self):
        if self.tree is None:
            return
        self.tree.clear()
        self._perms = list(get_profile().listAllPermissions())
        groups = {}
        for perm in self._perms:
            if perm.state() == QWebEnginePermission.State.Ask:
                continue
            origin = perm.origin()
            groups.setdefault(origin.host() or origin.toString(), []).append(perm)
        for host in sorted(groups):
            parent = QTreeWidgetItem(self.tree, [host])
            for perm in groups[host]:
                icon, label = perm_info(perm.permissionType())
                child = QTreeWidgetItem(parent, ["%s  %s" % (icon, label)])
                self.tree.setItemWidget(child, 1, make_state_combo(perm, self.reload))
            parent.setExpanded(True)
        if not groups:
            QTreeWidgetItem(self.tree, ["Пока нет сохранённых разрешений"])

    def reset_all(self):
        if self.tree is None:
            return
        for perm in self._perms:
            perm.reset()
        self.reload()


class SitePermissionsPopup(QDialog):
    """Окно «Настройки сайта» для открытой страницы (значок замка в адресной строке)."""

    TYPES = ["MediaVideoCapture", "MediaAudioCapture", "Geolocation", "Notifications",
             "ClipboardReadWrite", "DesktopVideoCapture"]

    def __init__(self, browser, url):
        super().__init__(browser)
        self.browser = browser
        self.setWindowTitle("Настройки сайта")
        self.setFixedWidth(430)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 18)
        lay.setSpacing(10)
        host = url.host() or "этой страницы"
        title = QLabel("🛡  " + host)
        title.setObjectName("dlgTitle")
        lay.addWidget(title)
        self.origin = url.adjusted(QUrl.UrlFormattingOption.RemovePath | QUrl.UrlFormattingOption.RemoveQuery
                                   | QUrl.UrlFormattingOption.RemoveFragment)
        self._perms = []
        if QWebEnginePermission is None or url.scheme() not in ("http", "https"):
            note = QLabel("Для этой страницы разрешения не настраиваются." if QWebEnginePermission
                          else "Эта версия Qt не поддерживает управление разрешениями.")
            note.setObjectName("muted")
            lay.addWidget(note)
        else:
            sub = QLabel("Что разрешено этому сайту:")
            sub.setObjectName("muted")
            lay.addWidget(sub)
            PT = QWebEnginePermission.PermissionType
            for name in self.TYPES:
                ptype = getattr(PT, name)
                perm = get_profile().queryPermission(self.origin, ptype)
                self._perms.append(perm)
                icon, label = perm_info(ptype)
                row = QHBoxLayout()
                row.addWidget(QLabel("%s  %s" % (icon, label)), 1)
                if perm.isValid():
                    row.addWidget(make_state_combo(perm))
                else:
                    na = QLabel("недоступно")
                    na.setObjectName("muted")
                    row.addWidget(na)
                lay.addLayout(row)
        buttons = QHBoxLayout()
        reset = QPushButton("Сбросить")
        reset.setToolTip("Сбросить все разрешения этого сайта")
        reset.clicked.connect(self._reset)
        all_btn = QPushButton("Все сайты…")
        all_btn.clicked.connect(self._open_all)
        close = QPushButton("Закрыть")
        close.setObjectName("primary")
        close.clicked.connect(self.accept)
        buttons.addWidget(reset)
        buttons.addWidget(all_btn)
        buttons.addStretch(1)
        buttons.addWidget(close)
        lay.addLayout(buttons)

    def _reset(self):
        for perm in self._perms:
            if perm.isValid():
                perm.reset()
        self.accept()

    def _open_all(self):
        self.accept()
        self.browser.open_settings("sites")


class SettingsDialog(QDialog):
    PAGES = [("general", "⚙   Основные"), ("look", "🎨   Внешний вид"), ("ai", "✨   ИИ и голос"),
             ("privacy", "🕵   Приватность"), ("passwords", "🔑   Пароли"),
             ("sites", "🛡   Сайты и разрешения"), ("about", "ℹ   Обновления")]

    def __init__(self, browser, page="general"):
        super().__init__(browser)
        self.browser = browser
        self.setWindowTitle("Настройки")
        self.setModal(True)
        self.resize(980, 700)
        self.setMinimumSize(840, 560)

        root = QHBoxLayout(self)
        root.setContentsMargins(20, 20, 20, 18)
        root.setSpacing(18)

        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        self.nav.setFixedWidth(220)
        self.stack = QStackedWidget()
        builders = {"general": self._page_general, "look": self._page_look, "ai": self._page_ai,
                    "privacy": self._page_privacy, "passwords": self._page_passwords,
                    "sites": self._page_sites, "about": self._page_about}
        for key, label in self.PAGES:
            item = QListWidgetItem(label)
            item.setSizeHint(QSize(190, 46))
            self.nav.addItem(item)
            self.stack.addWidget(self._wrap_page(label.split("   ", 1)[1], builders[key]()))
        self.nav.currentRowChanged.connect(self.stack.setCurrentIndex)
        keys = [k for k, _ in self.PAGES]
        self.nav.setCurrentRow(keys.index(page) if page in keys else 0)

        right = QVBoxLayout()
        right.addWidget(self.stack, 1)
        row = QHBoxLayout()
        row.addStretch()
        done = QPushButton("Готово")
        done.setObjectName("primary")
        done.setCursor(Qt.CursorShape.PointingHandCursor)
        done.clicked.connect(self.accept)
        row.addWidget(done)
        right.addLayout(row)
        root.addWidget(self.nav)
        root.addLayout(right, 1)

    def _wrap_page(self, heading, widgets):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        body = QWidget()
        lay = QVBoxLayout(body)
        lay.setContentsMargins(0, 0, 10, 0)
        lay.setSpacing(12)
        h = QLabel(heading)
        h.setObjectName("dlgTitle")
        lay.addWidget(h)
        for w in widgets:
            lay.addWidget(w)
        lay.addStretch(1)
        scroll.setWidget(body)
        return scroll

    # ---------- страницы ----------
    def _page_general(self):
        b = self.browser
        self.engine = QComboBox()
        self.engine.addItem("Google", "google")
        self.engine.addItem("surf search (без рекламы)", "surf")
        self.engine.setCurrentIndex(1 if b.search_engine() == "surf" else 0)
        self.engine.currentIndexChanged.connect(lambda _i: b.set_engine(self.engine.currentData()))
        engine_card = self._card("🔎  Поисковая система",
                                 "surf search — свои результаты без рекламы", self.engine)
        self.dir_btn = QPushButton("Изменить…")
        self.dir_btn.clicked.connect(self.choose_dir)
        self.dir_card, self.dir_desc = self._card_with_desc("⬇  Папка загрузок", b.download_dir(), self.dir_btn)
        self.default_btn = QPushButton("Сделать по умолчанию")
        self.default_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.default_btn.clicked.connect(b.make_default_browser)
        self.default_card, self.default_desc = self._card_with_desc(
            "🌐  Браузер по умолчанию",
            "HTML-файлы и ссылки http/https будут открываться в surf. "
            "В настройках Windows выберите surf в разделе «Приложения по умолчанию».",
            self.default_btn)
        return [engine_card, self.dir_card, self.default_card]

    def _page_look(self):
        b = self.browser
        self.toggle = Toggle(b.settings.get("winter", False))
        self.toggle.toggled.connect(b.set_winter)
        winter = self._card("❄  Зимняя тема", "Падающие снежинки на главной странице", self.toggle)
        return [winter, self._bg_card(), self._clock_card()]

    def _page_ai(self):
        return [self._ai_card(), self._voice_card()]

    def _page_sites(self):
        card = QFrame()
        card.setObjectName("card")
        v = QVBoxLayout(card)
        v.setContentsMargins(18, 14, 18, 14)
        v.setSpacing(8)
        name = QLabel("🛡  Разрешения сайтов")
        name.setObjectName("cardTitle")
        v.addWidget(name)
        self.perms = PermissionsPanel(self.browser)
        v.addWidget(self.perms)
        return [card]

    def _page_about(self):
        btn = QPushButton("Перейти к обновлениям")
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.clicked.connect(self.browser.open_releases_page)
        ver = self._card(
            "Версия %s" % APP_VERSION,
            "Автообновление отключено. Новые версии surf публикуются на GitHub: " + RELEASES_URL,
            btn)
        return [ver]

    # ---------- внешний вид: фон и часы ----------
    def _bg_card(self):
        b = self.browser
        s = b.settings
        card = QFrame()
        card.setObjectName("card")
        v = QVBoxLayout(card)
        v.setContentsMargins(18, 14, 18, 14)
        v.setSpacing(10)
        name = QLabel("🖼  Фон главной страницы")
        name.setObjectName("cardTitle")
        v.addWidget(name)
        desc = QLabel("Живые природные сцены или своё фото и видео. Для видео лучше формат WebM (VP9): "
                      "MP4 с кодеком H.264 в surf не воспроизводится.")
        desc.setObjectName("muted")
        desc.setWordWrap(True)
        v.addWidget(desc)

        grid = QGridLayout()
        grid.setSpacing(8)
        self.bg_group = QButtonGroup(self)
        self.bg_group.setExclusive(True)
        self.bg_tiles = []
        options = [("none", "", "Без фона", ("#0a1a33", "#060d1b", "#0a1a33"))]
        options += [("scene", sid, label, cols) for sid, label, cols in SCENES]
        cur_type, cur_val = s.get("bg_type", "none"), s.get("bg_value", "")
        for i, (typ, val, label, cols) in enumerate(options):
            btn = QPushButton(label)
            btn.setCheckable(True)
            btn.setMinimumHeight(64)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setStyleSheet(
                "QPushButton { background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 %s, stop:0.55 %s, stop:1 %s);"
                " color: white; border: 2px solid transparent; border-radius: 12px; font-weight: bold; }"
                "QPushButton:checked { border: 2px solid #38bdf8; }" % cols)
            btn.setChecked(typ == cur_type and (typ == "none" or val == cur_val))
            btn.clicked.connect(lambda _=False, t=typ, v_=val: self._set_bg(t, v_))
            self.bg_group.addButton(btn)
            self.bg_tiles.append(btn)
            grid.addWidget(btn, i // 3, i % 3)
        v.addLayout(grid)

        row = QHBoxLayout()
        pick = QPushButton("Своё фото или видео…")
        pick.clicked.connect(self._pick_bg_file)
        self.bg_file_label = QLabel(cur_val if cur_type == "file" else "")
        self.bg_file_label.setObjectName("muted")
        row.addWidget(pick)
        row.addWidget(self.bg_file_label, 1)
        v.addLayout(row)

        url_row = QHBoxLayout()
        self.bg_url = QLineEdit(cur_val if cur_type == "url" else "")
        self.bg_url.setPlaceholderText("Или ссылка на фото/видео: https://…")
        apply_url = QPushButton("Применить ссылку")
        apply_url.clicked.connect(self._apply_bg_url)
        url_row.addWidget(self.bg_url, 1)
        url_row.addWidget(apply_url)
        v.addLayout(url_row)

        dim_row = QHBoxLayout()
        dim_row.addWidget(QLabel("Затемнение:"))
        self.bg_dim = QSlider(Qt.Orientation.Horizontal)
        self.bg_dim.setRange(0, 70)
        self.bg_dim.setValue(int(s.get("bg_dim", 25)))
        self.bg_dim.valueChanged.connect(b.set_bg_dim)
        dim_row.addWidget(self.bg_dim, 1)
        v.addLayout(dim_row)
        return card

    def _set_bg(self, typ, val):
        self.browser.set_background(typ, val)
        self.bg_file_label.setText("")
        if typ != "url":
            self.bg_url.setText("")

    def _clear_tiles(self):
        self.bg_group.setExclusive(False)
        for t in self.bg_tiles:
            t.setChecked(False)
        self.bg_group.setExclusive(True)

    def _pick_bg_file(self):
        name = self.browser.choose_background_file(self)
        if name:
            self._clear_tiles()
            self.browser.set_background("file", name)
            self.bg_file_label.setText(name)
            self.bg_url.setText("")

    def _apply_bg_url(self):
        url = self.bg_url.text().strip()
        if not url.startswith(("http://", "https://")):
            QMessageBox.information(self, "Фон", "Вставьте прямую ссылку на фото или видео (https://…).")
            return
        self._clear_tiles()
        self.browser.set_background("url", url)
        self.bg_file_label.setText("")

    def _clock_card(self):
        b = self.browser
        s = b.settings
        card = QFrame()
        card.setObjectName("card")
        v = QVBoxLayout(card)
        v.setContentsMargins(18, 14, 18, 14)
        v.setSpacing(8)
        name = QLabel("🕐  Время на главной странице")
        name.setObjectName("cardTitle")
        v.addWidget(name)
        desc = QLabel("Часы и дата показываются на главной странице. Выберите часовой пояс и формат времени.")
        desc.setObjectName("muted")
        desc.setWordWrap(True)
        v.addWidget(desc)
        self.tz = QComboBox()
        for code, label in TIMEZONES:
            self.tz.addItem(label if not code else "%s  (%s)" % (label, code), code)
        codes = [c for c, _ in TIMEZONES]
        self.tz.setCurrentIndex(codes.index(s.get("timezone", "")) if s.get("timezone", "") in codes else 0)
        self.tz.currentIndexChanged.connect(lambda _i: b.set_timezone(self.tz.currentData() or ""))
        v.addWidget(self.tz)
        row = QHBoxLayout()
        row.addWidget(QLabel("Формат:"))
        self.h12 = QComboBox()
        self.h12.addItem("24 часа", False)
        self.h12.addItem("12 часов (AM/PM)", True)
        self.h12.setCurrentIndex(1 if s.get("hour12", False) else 0)
        self.h12.currentIndexChanged.connect(lambda _i: b.set_hour12(bool(self.h12.currentData())))
        row.addWidget(self.h12, 1)
        v.addLayout(row)
        return card

    # ---------- приватность ----------
    def _privacy_section(self, title, desc, items):
        card = QFrame()
        card.setObjectName("card")
        v = QVBoxLayout(card)
        v.setContentsMargins(18, 14, 18, 14)
        v.setSpacing(10)
        name = QLabel(title)
        name.setObjectName("cardTitle")
        name.setWordWrap(True)
        v.addWidget(name)
        if desc:
            d = QLabel(desc)
            d.setObjectName("muted")
            d.setWordWrap(True)
            v.addWidget(d)
        for label, sub, key in items:
            row = QHBoxLayout()
            row.setSpacing(10)
            texts = QVBoxLayout()
            texts.setSpacing(2)
            lab = QLabel(label)
            lab.setObjectName("rowName")
            lab.setWordWrap(True)
            texts.addWidget(lab)
            if sub:
                s = QLabel(sub)
                s.setObjectName("muted")
                s.setWordWrap(True)
                texts.addWidget(s)
            row.addLayout(texts, 1)
            tog = Toggle(bool(self.browser.settings.get(key, DEFAULT_SETTINGS.get(key, False))))
            tog.toggled.connect(lambda on, k=key: self.browser.set_privacy(k, bool(on)))
            self._privacy_toggles[key] = tog
            row.addWidget(tog, 0, Qt.AlignmentFlag.AlignTop)
            v.addLayout(row)
        return card

    def _page_privacy(self):
        b = self.browser
        s = b.settings
        self._privacy_toggles = {}
        out = []
        balance_btn = QPushButton("Включить баланс")
        balance_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        balance_btn.clicked.connect(lambda: self._privacy_preset("balance"))
        balance_card = QFrame()
        balance_card.setObjectName("card")
        bv = QVBoxLayout(balance_card)
        bv.setContentsMargins(18, 14, 18, 14)
        bv.setSpacing(8)
        bname = QLabel("⚖  Баланс")
        bname.setObjectName("cardTitle")
        bname.setWordWrap(True)
        bv.addWidget(bname)
        bdesc = QLabel(
            "Обычная приватность без жёстких ограничений: блокировка рекламы и трекеров, "
            "сторонних cookies и меток слежки. Без подмены отпечатка, отключения WebGL и очистки при выходе.")
        bdesc.setObjectName("muted")
        bdesc.setWordWrap(True)
        bv.addWidget(bdesc)
        bv.addWidget(balance_btn)
        out.append(balance_card)
        preset_btn = QPushButton("Включить максимум")
        preset_btn.setObjectName("primary")
        preset_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        preset_btn.clicked.connect(lambda: self._privacy_preset("max"))
        preset_card = QFrame()
        preset_card.setObjectName("card")
        pv = QVBoxLayout(preset_card)
        pv.setContentsMargins(18, 14, 18, 14)
        pv.setSpacing(8)
        pname = QLabel("🕵  Максимум приватности")
        pname.setObjectName("cardTitle")
        pname.setWordWrap(True)
        pv.addWidget(pname)
        pdesc = QLabel(
            "Одним нажатием включает все сильные защиты: блокировку трекеров и сторонних запросов, "
            "защиту от отпечатка, WebRTC, HTTPS и очистку при выходе. Часть сайтов может работать хуже.")
        pdesc.setObjectName("muted")
        pdesc.setWordWrap(True)
        pv.addWidget(pdesc)
        pv.addWidget(preset_btn)
        out.append(preset_card)
        out.append(self._privacy_section(
            "🚫  Блокировщик рекламы",
            "Убирает рекламные баннеры, всплывающие блоки и рекламные сети на сайтах.",
            [
                ("Блокировать рекламу",
                 "Рекламные домены и сторонние рекламные запросы не загрузятся", "adblock_enabled"),
                ("Скрывать рекламные блоки",
                 "Прятать оставшиеся баннеры и рекламные вставки на страницах", "adblock_hide"),
            ]))
        out.append(self._privacy_section(
            "🛡  Защита от слежки",
            "Блокировка трекеров, аналитики и лишних заголовков.",
            [
                ("Блокировать трекеры и аналитику",
                 "Аналитические трекеры и сбор статистики не загрузятся", "privacy_block_trackers"),
                ("Запрещать сторонние cookies",
                 "Cookies только с открытого сайта", "privacy_block_3p_cookies"),
                ("Блокировать сторонние запросы",
                 "Полная изоляция от других доменов. Может ломать входы и виджеты",
                 "privacy_block_third_party"),
                ("Убирать метки слежки из ссылок",
                 "Удаляет utm_*, fbclid, gclid, yclid и другие параметры", "privacy_strip_params"),
                ("Только HTTPS",
                 "Автоматически переводить http:// на https://", "privacy_https_only"),
                ("Не отправлять Referer",
                 "Сайты не узнают, с какой страницы вы пришли", "privacy_no_referrer"),
                ("Do Not Track (DNT)",
                 "Заголовок DNT: 1 — просьба не отслеживать", "privacy_dnt"),
                ("Global Privacy Control (GPC)",
                 "Заголовок Sec-GPC: 1 — сигнал отказа от слежки", "privacy_gpc"),
            ]))
        out.append(self._privacy_section(
            "🎭  Защита от отпечатка",
            "Мешает сайтам собирать «цифровой отпечаток» устройства.",
            [
                ("Подменять отпечаток браузера",
                 "Шум в canvas, подмена WebGL, плагинов и характеристик устройства",
                 "privacy_fingerprint"),
                ("Отключить WebGL",
                 "Снижает точность отпечатка, но ломает 3D и карты", "privacy_block_webgl"),
                ("Ограничить WebRTC",
                 "Сайты видят только публичный IP, локальный адрес скрыт", "privacy_block_webrtc"),
                ("Не давать скриптам буфер обмена",
                 "Запретить чтение и запись буфера обмена из JavaScript", "privacy_block_clipboard"),
                ("Отключить DNS-prefetch",
                 "Браузер не будет заранее резолвить домены ссылок", "privacy_block_dns_prefetch"),
                ("Запретить ping-атрибуты ссылок",
                 "Блокирует скрытые отчёты о кликах", "privacy_block_ping"),
                ("Подменять часовой пояс на UTC",
                 "Сайты не увидят ваш реальный часовой пояс", "privacy_spoof_tz"),
                ("Подменять язык на en-US",
                 "Accept-Language и navigator.language как у англоязычного Chrome",
                 "privacy_spoof_lang"),
            ]))
        ua_combo = QComboBox()
        ua_combo.addItem("Стандартный Chrome / Windows", "desktop")
        ua_combo.addItem("По умолчанию (Qt)", "default")
        ua_combo.setCurrentIndex(0 if s.get("privacy_ua", "desktop") == "desktop" else 1)
        ua_combo.currentIndexChanged.connect(
            lambda _i: b.set_privacy_value("privacy_ua", ua_combo.currentData()))
        self._privacy_ua_combo = ua_combo
        ua_card = QFrame()
        ua_card.setObjectName("card")
        uv = QVBoxLayout(ua_card)
        uv.setContentsMargins(18, 14, 18, 14)
        uv.setSpacing(8)
        uname = QLabel("🪪  User-Agent")
        uname.setObjectName("cardTitle")
        uname.setWordWrap(True)
        uv.addWidget(uname)
        udesc = QLabel("Каким браузером представляться сайтам")
        udesc.setObjectName("muted")
        udesc.setWordWrap(True)
        uv.addWidget(udesc)
        uv.addWidget(ua_combo)
        out.append(ua_card)
        out.append(self._privacy_section(
            "🛠  Жёсткие ограничения",
            "Максимальная приватность ценой удобства. Главная страница surf продолжит работать.",
            [
                ("Отключить JavaScript на сайтах",
                 "Сайты без скриптов: максимум приватности, но многие не работают", "privacy_block_js"),
                ("Не загружать изображения на сайтах",
                 "Экономия трафика и меньше слежки через картинки", "privacy_block_images"),
                ("Автоматически отклонять запросы доступа",
                 "Камера, микрофон, геолокация, уведомления — всегда запрещать", "privacy_auto_deny"),
            ]))
        auto_card = QFrame()
        auto_card.setObjectName("card")
        cv = QVBoxLayout(auto_card)
        cv.setContentsMargins(18, 14, 18, 14)
        cv.setSpacing(8)
        cname = QLabel("⏲  Автоочистка cookies")
        cname.setObjectName("cardTitle")
        cname.setWordWrap(True)
        cv.addWidget(cname)
        cdesc = QLabel("По умолчанию выключена. Если включить, surf будет периодически удалять все cookies "
                       "(или при закрытии браузера). Сайты могут разлогинивать.")
        cdesc.setObjectName("muted")
        cdesc.setWordWrap(True)
        cv.addWidget(cdesc)
        crow = QHBoxLayout()
        crow.addWidget(QLabel("Как часто:"))
        clean_combo = QComboBox()
        clean_options = [(5, "Каждые 5 минут"), (15, "Каждые 15 минут"), (30, "Каждые 30 минут"),
                         (60, "Каждый час"), (180, "Каждые 3 часа"), (720, "Каждые 12 часов"),
                         (0, "При закрытии браузера")]
        for minutes, label in clean_options:
            clean_combo.addItem(label, minutes)
        cur_minutes = int(s.get("auto_cookie_clean_minutes", 30) or 0)
        mins = [m for m, _ in clean_options]
        clean_combo.setCurrentIndex(mins.index(cur_minutes) if cur_minutes in mins else 2)
        clean_combo.currentIndexChanged.connect(
            lambda _i: b.set_privacy_value("auto_cookie_clean_minutes", int(clean_combo.currentData())))
        self._auto_clean_combo = clean_combo
        crow.addWidget(clean_combo, 1)
        cv.addLayout(crow)
        for label, sub, key in [
            ("Включить автоочистку cookies",
             "Пока выключено, cookies не удаляются автоматически", "auto_cookie_clean_enabled"),
            ("Очищать также кэш и историю",
             "Вместе с cookies удалять кэш и историю посещений", "auto_cookie_clean_extras"),
        ]:
            row = QHBoxLayout()
            texts = QVBoxLayout()
            texts.setSpacing(2)
            lab = QLabel(label)
            lab.setObjectName("rowName")
            lab.setWordWrap(True)
            texts.addWidget(lab)
            sublab = QLabel(sub)
            sublab.setObjectName("muted")
            sublab.setWordWrap(True)
            texts.addWidget(sublab)
            row.addLayout(texts, 1)
            tog = Toggle(bool(b.settings.get(key, DEFAULT_SETTINGS.get(key, False))))
            tog.toggled.connect(lambda on, k=key: b.set_privacy(k, bool(on)))
            self._privacy_toggles[key] = tog
            row.addWidget(tog, 0, Qt.AlignmentFlag.AlignTop)
            cv.addLayout(row)
        out.append(auto_card)
        out.append(self._privacy_section(
            "🧹  Очистка данных",
            "Управление тем, что surf хранит на диске.",
            [
                ("Сессионные cookies",
                 "Cookies хранятся только до закрытия браузера", "privacy_session_cookies"),
                ("Кэш только в памяти",
                 "Не записывать кэш страниц на диск", "privacy_memory_cache"),
                ("Очищать куки, кэш и историю при выходе",
                 "Автоматическая уборка после закрытия браузера", "privacy_clean_exit"),
                ("Стирать все данные сайтов при выходе",
                 "При следующем запуске профиль и кэш удаляются полностью", "privacy_wipe_exit"),
            ]))
        card = QFrame()
        card.setObjectName("card")
        v = QVBoxLayout(card)
        v.setContentsMargins(18, 14, 18, 14)
        v.setSpacing(8)
        name = QLabel("🧽  Очистить сейчас")
        name.setObjectName("cardTitle")
        name.setWordWrap(True)
        v.addWidget(name)
        desc = QLabel("Куки, кэш и историю можно стереть прямо сейчас. Полная очистка профиля "
                      "(localStorage, Service Worker и т. п.) выполнится при следующем запуске.")
        desc.setObjectName("muted")
        desc.setWordWrap(True)
        v.addWidget(desc)
        clear_btn = QPushButton("Очистить куки и кэш")
        clear_btn.clicked.connect(self._clear_privacy_now)
        wipe_btn = QPushButton("Стереть все данные…")
        wipe_btn.setObjectName("danger")
        wipe_btn.clicked.connect(self._wipe_privacy_now)
        v.addWidget(clear_btn)
        v.addWidget(wipe_btn)
        out.append(card)
        return out

    def _privacy_preset(self, mode="max"):
        b = self.browser
        preset = PRIVACY_BALANCE_PRESET if mode == "balance" else PRIVACY_PRESET
        for k, v in preset.items():
            b.settings[k] = v
        save_settings(b.settings)
        b.apply_privacy_settings()
        for k, tog in self._privacy_toggles.items():
            tog.blockSignals(True)
            tog.setChecked(bool(b.settings.get(k, DEFAULT_SETTINGS.get(k, False))))
            tog.blockSignals(False)
        if hasattr(self, "_privacy_ua_combo"):
            self._privacy_ua_combo.blockSignals(True)
            self._privacy_ua_combo.setCurrentIndex(
                0 if b.settings.get("privacy_ua", "desktop") == "desktop" else 1)
            self._privacy_ua_combo.blockSignals(False)
        if hasattr(self, "_auto_clean_combo"):
            self._auto_clean_combo.blockSignals(True)
            options = [self._auto_clean_combo.itemData(i) for i in range(self._auto_clean_combo.count())]
            want = int(b.settings.get("auto_cookie_clean_minutes", 30) or 0)
            self._auto_clean_combo.setCurrentIndex(options.index(want) if want in options else 2)
            self._auto_clean_combo.blockSignals(False)
        if mode == "balance":
            QMessageBox.information(
                self, "Приватность",
                "Включён режим «Баланс»: обычная приватность без жёстких ограничений.")
        else:
            QMessageBox.information(
                self, "Приватность",
                "Включён режим максимальной приватности. Некоторые сайты могут работать хуже — "
                "при необходимости отключите отдельные пункты.")

    def _clear_privacy_now(self):
        self.browser.clear_privacy_data(wipe=False)
        QMessageBox.information(self, "Приватность", "Куки, кэш и история очищены.")

    def _wipe_privacy_now(self):
        if QMessageBox.question(
                self, "Стереть все данные",
                "Все данные сайтов (включая localStorage и входы) будут удалены. Продолжить?"
        ) != QMessageBox.StandardButton.Yes:
            return
        self.browser.clear_privacy_data(wipe=True)
        QMessageBox.information(
            self, "Приватность",
            "Куки, кэш и история очищены. Остатки профиля удалятся при следующем запуске surf.")

    # ---------- пароли ----------
    def _page_passwords(self):
        b = self.browser
        s = b.settings
        card = QFrame()
        card.setObjectName("card")
        v = QVBoxLayout(card)
        v.setContentsMargins(18, 14, 18, 14)
        v.setSpacing(8)
        name = QLabel("🔑  Менеджер паролей")
        name.setObjectName("cardTitle")
        v.addWidget(name)
        desc = QLabel("Пароли хранятся только на этом компьютере в зашифрованном виде (AES-256, ключ из "
                      "мастер-пароля). Surf может предлагать их сохранять и подставлять в формы входа.")
        desc.setObjectName("muted")
        desc.setWordWrap(True)
        v.addWidget(desc)
        self.vault_status = QLabel("")
        self.vault_status.setWordWrap(True)
        v.addWidget(self.vault_status)
        row = QHBoxLayout()
        open_btn = QPushButton("Открыть менеджер паролей")
        open_btn.setObjectName("primary")
        open_btn.clicked.connect(lambda: (b.open_vault_manager(), self._refresh_vault()))
        lock_btn = QPushButton("Заблокировать")
        lock_btn.clicked.connect(lambda: (b.vault.lock(), self._refresh_vault()))
        wipe = QPushButton("Удалить хранилище…")
        wipe.setObjectName("danger")
        wipe.clicked.connect(self._wipe_vault)
        row.addWidget(open_btn)
        row.addWidget(lock_btn)
        row.addStretch(1)
        row.addWidget(wipe)
        v.addLayout(row)
        self._refresh_vault()

        self.offer_toggle = Toggle(s.get("vault_offer_save", True))
        self.offer_toggle.toggled.connect(lambda on: b.set_setting("vault_offer_save", bool(on)))
        offer = self._card("💾  Предлагать сохранить пароль", "После входа на сайт спросить, сохранить ли пароль",
                           self.offer_toggle)
        self.fill_toggle = Toggle(s.get("vault_autofill", True))
        self.fill_toggle.toggled.connect(lambda on: b.set_setting("vault_autofill", bool(on)))
        fill = self._card("✍  Предлагать автозаполнение", "Когда на странице есть форма входа, показать кнопку «Заполнить»",
                          self.fill_toggle)
        self.lock_combo = QComboBox()
        for minutes, label in [(5, "5 минут"), (15, "15 минут"), (30, "30 минут"), (60, "1 час"),
                               (0, "Только при закрытии браузера")]:
            self.lock_combo.addItem(label, minutes)
        cur = int(s.get("vault_autolock_min", 15))
        idx = [self.lock_combo.itemData(i) for i in range(self.lock_combo.count())].index(cur) \
            if cur in [0, 5, 15, 30, 60] else 1
        self.lock_combo.setCurrentIndex(idx)
        self.lock_combo.currentIndexChanged.connect(
            lambda _i: b.set_setting("vault_autolock_min", int(self.lock_combo.currentData())))
        lock = self._card("⏱  Автоблокировка", "Через сколько бездействия снова спрашивать мастер-пароль",
                          self.lock_combo)
        return [card, offer, fill, lock]

    def _refresh_vault(self):
        v = self.browser.vault
        if not Vault.available():
            text, color = CRYPTO_HELP, "#fbbf24"
        elif not v.exists():
            text, color = "Хранилище ещё не создано. Оно создастся при первом сохранении пароля.", "#9fc4ee"
        elif v.is_unlocked():
            text, color = "🔓 Разблокировано. Записей: %d." % len(v.entries), "#4ade80"
        else:
            text, color = "🔒 Заблокировано мастер-паролем.", "#9fc4ee"
        self.vault_status.setText(text)
        self.vault_status.setStyleSheet("color: %s;" % color)

    def _wipe_vault(self):
        v = self.browser.vault
        if not v.exists():
            return
        if QMessageBox.question(
                self, "Удалить хранилище",
                "Все сохранённые пароли будут удалены без возможности восстановления. Продолжить?"
        ) == QMessageBox.StandardButton.Yes:
            v.destroy()
            self._refresh_vault()

    # ---------- общие заготовки ----------
    def _card_with_desc(self, title, desc, widget):
        card = QFrame()
        card.setObjectName("card")
        row = QHBoxLayout(card)
        row.setContentsMargins(18, 14, 18, 14)
        texts = QVBoxLayout()
        texts.setSpacing(3)
        name = QLabel(title)
        name.setObjectName("cardTitle")
        d = QLabel(desc)
        d.setObjectName("muted")
        d.setWordWrap(True)
        texts.addWidget(name)
        texts.addWidget(d)
        row.addLayout(texts, 1)
        row.addSpacing(12)
        row.addWidget(widget)
        return card, d

    def _card(self, title, desc, widget):
        return self._card_with_desc(title, desc, widget)[0]

    def _save(self):
        save_settings(self.browser.settings)
        self.browser.ai_push_state()

    # ---------- карточка «Режим ИИ» ----------
    def _ai_card(self):
        s = self.browser.settings
        card = QFrame()
        card.setObjectName("card")
        v = QVBoxLayout(card)
        v.setContentsMargins(18, 14, 18, 14)
        v.setSpacing(8)

        name = QLabel("✨  Режим ИИ")
        name.setObjectName("cardTitle")
        v.addWidget(name)
        desc = QLabel("Бесплатный ИИ по вашему API-ключу. Ключ хранится только на этом компьютере.")
        desc.setObjectName("muted")
        desc.setWordWrap(True)
        v.addWidget(desc)

        row = QHBoxLayout()
        self.prov = QComboBox()
        for k in PROVIDER_ORDER:
            self.prov.addItem(PROVIDERS[k]["name"], k)
        cur = s.get("ai_provider", "groq")
        self.prov.setCurrentIndex(PROVIDER_ORDER.index(cur) if cur in PROVIDER_ORDER else 0)
        self.get_key = QPushButton("Получить ключ")
        row.addWidget(self.prov, 1)
        row.addWidget(self.get_key)
        v.addLayout(row)

        self.hint = QLabel("")
        self.hint.setObjectName("muted")
        self.hint.setWordWrap(True)
        v.addWidget(self.hint)

        self.key = QLineEdit()
        self.key.setEchoMode(QLineEdit.EchoMode.Password)
        self.key.setPlaceholderText("Вставьте API-ключ")
        v.addWidget(self.key)

        row2 = QHBoxLayout()
        self.model = QComboBox()
        self.model.setEditable(True)
        self.check = QPushButton("Проверить ключ")
        row2.addWidget(self.model, 1)
        row2.addWidget(self.check)
        v.addLayout(row2)

        self.base = QLineEdit()
        self.base.setPlaceholderText("Адрес API, например https://api.example.com/v1")
        v.addWidget(self.base)

        self.status = QLabel("")
        self.status.setObjectName("muted")
        self.status.setWordWrap(True)
        v.addWidget(self.status)

        self._load_provider()
        self.prov.currentIndexChanged.connect(self._on_provider)
        self.key.editingFinished.connect(self._on_key)
        self.model.currentTextChanged.connect(self._on_model)
        self.base.editingFinished.connect(self._on_base)
        self.get_key.clicked.connect(self._open_keys_page)
        self.check.clicked.connect(self._check_key)
        return card

    def _prov(self):
        return self.prov.currentData() or "groq"

    def _load_provider(self):
        s = self.browser.settings
        prov = self._prov()
        info = PROVIDERS[prov]
        self.key.setText((s.get("ai_keys") or {}).get(prov, ""))
        self.model.blockSignals(True)
        self.model.clear()
        if info["model"]:
            self.model.addItem(info["model"])
        self.model.setCurrentText((s.get("ai_models") or {}).get(prov) or info["model"])
        self.model.blockSignals(False)
        self.base.setVisible(prov == "custom")
        self.base.setText(s.get("ai_base_url", ""))
        self.get_key.setEnabled(bool(info["keys_url"]))
        self.hint.setText(info["hint"])
        self.status.setText("")

    def _on_provider(self, _index):
        self.browser.settings["ai_provider"] = self._prov()
        self._load_provider()
        self._save()

    def _on_key(self):
        keys = self.browser.settings.setdefault("ai_keys", {})
        keys[self._prov()] = self.key.text().strip()
        self._save()

    def _on_model(self, text):
        models = self.browser.settings.setdefault("ai_models", {})
        models[self._prov()] = text.strip()
        self._save()

    def _on_base(self):
        self.browser.settings["ai_base_url"] = self.base.text().strip()
        self._save()

    def _open_keys_page(self):
        QDesktopServices.openUrl(QUrl(PROVIDERS[self._prov()]["keys_url"]))

    def _set_status(self, text, ok):
        try:
            self.status.setText(text)
            self.status.setStyleSheet("color: %s;" % ("#4ade80" if ok else "#f87171"))
        except RuntimeError:  # окно уже закрыто
            pass

    def _check_key(self):
        self._on_key()
        self._on_base()
        if not self.key.text().strip():
            self._set_status("Сначала вставьте API-ключ.", False)
            return
        self._set_status("Проверяю…", True)

        def ok(ids):
            try:
                current = self.model.currentText().strip()
                self.model.blockSignals(True)
                self.model.clear()
                self.model.addItems(ids)
                self.model.setCurrentText(current or (ids[0] if ids else ""))
                self.model.blockSignals(False)
            except RuntimeError:
                return
            note = "" if (not ids or current in ids) else " Выбранной модели нет в списке: выберите другую."
            self._set_status("✓ Ключ работает. Доступно моделей: %d.%s" % (len(ids), note), True)

        self.browser.ai.list_models(ok, lambda msg: self._set_status("✗ " + msg, False))

    # ---------- карточка «Голосовой ввод» ----------
    def _voice_card(self):
        s = self.browser.settings
        card = QFrame()
        card.setObjectName("card")
        v = QVBoxLayout(card)
        v.setContentsMargins(18, 14, 18, 14)
        v.setSpacing(8)
        name = QLabel("🎤  Голосовой ввод")
        name.setObjectName("cardTitle")
        v.addWidget(name)
        desc = QLabel("Распознавание речи через Groq Whisper (бесплатно). Если выше выбран Groq, "
                      "отдельный ключ не нужен.")
        desc.setObjectName("muted")
        desc.setWordWrap(True)
        v.addWidget(desc)

        self.vkey = QLineEdit()
        self.vkey.setEchoMode(QLineEdit.EchoMode.Password)
        self.vkey.setPlaceholderText("Ключ Groq для голоса (необязательно)")
        self.vkey.setText(s.get("voice_key", ""))
        self.vkey.editingFinished.connect(self._on_voice_key)
        v.addWidget(self.vkey)

        row = QHBoxLayout()
        row.addWidget(QLabel("Язык речи:"))
        self.vlang = QComboBox()
        for code, label in VOICE_LANGS:
            self.vlang.addItem(label, code)
        idx = [c for c, _ in VOICE_LANGS].index(s.get("voice_lang", "")) \
            if s.get("voice_lang", "") in [c for c, _ in VOICE_LANGS] else 0
        self.vlang.setCurrentIndex(idx)
        self.vlang.currentIndexChanged.connect(self._on_voice_lang)
        row.addWidget(self.vlang, 1)
        v.addLayout(row)
        return card

    def _on_voice_key(self):
        self.browser.settings["voice_key"] = self.vkey.text().strip()
        self._save()

    def _on_voice_lang(self, _index):
        self.browser.settings["voice_lang"] = self.vlang.currentData() or ""
        self._save()

    # ---------- остальное ----------
    def choose_dir(self):
        folder = QFileDialog.getExistingDirectory(self, "Папка загрузок", self.browser.download_dir())
        if folder:
            self.browser.settings["download_dir"] = folder
            save_settings(self.browser.settings)
            self.dir_desc.setText(folder)

class TabBar(QTabBar):
    """Панель вкладок: кнопка «+» стоит сразу после последней вкладки (как в Chrome)."""

    newTabRequested = pyqtSignal()
    closeRequested = pyqtSignal(int)

    def __init__(self):
        super().__init__()
        # Кнопку нужно создать ДО настроек ниже: они вызывают tabLayoutChange
        self.plus = QToolButton(self)
        self.plus.setObjectName("tabPlus")
        self.plus.setText("+")
        self.plus.setToolTip("Новая вкладка (Ctrl+T)")
        self.plus.setFixedSize(30, 30)
        self.plus.setCursor(Qt.CursorShape.PointingHandCursor)
        self.plus.clicked.connect(lambda: self.newTabRequested.emit())

        self.setExpanding(False)
        self.setDrawBase(False)
        self.setElideMode(Qt.TextElideMode.ElideRight)

    def tabInserted(self, index):
        super().tabInserted(index)
        btn = QToolButton()
        btn.setObjectName("tabClose")
        btn.setText("✕")
        btn.setFixedSize(20, 20)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.clicked.connect(lambda _=False, b=btn: self._close_clicked(b))
        self.setTabButton(index, QTabBar.ButtonPosition.RightSide, btn)
        QTimer.singleShot(0, self.place_plus)

    def tabRemoved(self, index):
        super().tabRemoved(index)
        QTimer.singleShot(0, self.place_plus)

    def tabLayoutChange(self):
        super().tabLayoutChange()
        self.place_plus()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.place_plus()

    def _close_clicked(self, btn):
        for i in range(self.count()):
            if self.tabButton(i, QTabBar.ButtonPosition.RightSide) is btn:
                self.closeRequested.emit(i)
                return

    def mouseReleaseEvent(self, event):
        # Закрытие вкладки средней кнопкой мыши (колёсиком), как в Chrome
        if event.button() == Qt.MouseButton.MiddleButton:
            i = self.tabAt(event.position().toPoint())
            if i >= 0:
                self.closeRequested.emit(i)
                return
        super().mouseReleaseEvent(event)

    def place_plus(self):
        if not hasattr(self, "plus"):
            return
        n = self.count()
        x = 6 if n == 0 else self.tabRect(n - 1).right() + 8
        x = min(x, max(0, self.width() - self.plus.width() - 4))
        self.plus.move(x, (self.height() - self.plus.height()) // 2 + 2)
        self.plus.raise_()


class Tabs(QTabWidget):
    def __init__(self):
        super().__init__()
        self.tab_bar = TabBar()
        self.setTabBar(self.tab_bar)
        self.setMovable(True)
        self.setDocumentMode(True)


class SurfPage(QWebEnginePage):
    """Страница, которая перехватывает служебные ссылки surf://..."""

    def __init__(self, browser, owner_view):
        super().__init__(get_profile(), owner_view)
        self.browser = browser
        self.owner_view = owner_view
        self.settings().setAttribute(
            QWebEngineSettings.WebAttribute.FullScreenSupportEnabled, True
        )
        self.fullScreenRequested.connect(browser.on_fullscreen_requested)
        if QWebEnginePermission is not None and hasattr(self, "permissionRequested"):
            # объект запроса действует только во время сигнала, поэтому делаем копию сразу
            self.permissionRequested.connect(
                lambda perm: browser.on_permission_requested(owner_view, QWebEnginePermission(perm)))

    def javaScriptConsoleMessage(self, level, message, line, source):
        if message.startswith("__SURF__:"):
            kind, _, payload = message[len("__SURF__:"):].partition(":")
            try:
                data = json.loads(payload)
            except ValueError:
                return
            self.browser.on_page_message(self.owner_view, kind, data)
            return
        self.browser.on_console(self.owner_view, level, message, line, source)

    def acceptNavigationRequest(self, url, nav_type, is_main_frame):
        if url.scheme() == "surf":
            view = self.owner_view
            QTimer.singleShot(0, lambda: self.browser.handle_surf_url(url, view))
            return False
        if url.host() == "surf.search" and url.scheme() in ("http", "https"):
            query = QUrlQuery(url).queryItemValue("q", QUrl.ComponentFormattingOption.FullyDecoded)
            view = self.owner_view
            QTimer.singleShot(0, lambda: self.browser.surf_search(query, view))
            return False
        return super().acceptNavigationRequest(url, nav_type, is_main_frame)


class WebView(QWebEngineView):
    def __init__(self, browser):
        super().__init__()
        self.browser = browser
        self.setPage(SurfPage(browser, self))
        self.urlChanged.connect(lambda _u, v=self: browser.apply_page_privacy(v))

    def createWindow(self, _type):
        return self.browser.add_tab(blank=True)

    def contextMenuEvent(self, event):
        req = self.lastContextMenuRequest()
        if req is None:
            return  # меню строится только в ответ на настоящий правый клик
        browser = self.browser
        if self is getattr(browser, "ai_view", None):
            menu = self.createStandardContextMenu()
            menu.aboutToHide.connect(menu.deleteLater)
            menu.popup(event.globalPos())
            return
        W = QWebEnginePage.WebAction
        selected = req.selectedText().strip()
        link = req.linkUrl().toString() if req.linkUrl().isValid() else ""
        media_url = req.mediaUrl().toString()
        is_image = req.mediaType() == QWebEngineContextMenuRequest.MediaType.MediaTypeImage and bool(media_url)
        editable = req.isContentEditable()
        pos = req.position()
        menu = QMenu(self)

        def add(text, fn, enabled=True, shortcut=""):
            act = menu.addAction(text + ("\t" + shortcut if shortcut else ""))
            act.setEnabled(enabled)
            act.triggered.connect(lambda _=False: fn())
            return act

        def page_action(action):
            return lambda: self.triggerPageAction(action)

        started = False
        if editable:
            add("Вырезать", page_action(W.Cut), True, "Ctrl+X")
            add("Копировать", page_action(W.Copy), True, "Ctrl+C")
            add("Вставить", page_action(W.Paste), True, "Ctrl+V")
            add("Выделить всё", page_action(W.SelectAll), True, "Ctrl+A")
            started = True
        elif selected:
            add("Копировать", page_action(W.Copy), True, "Ctrl+C")
            add("✨ Спросить ИИ про выделенное", lambda: browser.ai_ask_selection(selected))
            short = selected if len(selected) <= 28 else selected[:28] + "…"
            add("Искать «%s»" % short, lambda: browser.search_in_new_tab(selected))
            started = True
        if link:
            if started:
                menu.addSeparator()
            add("Открыть ссылку в новой вкладке", lambda: browser.add_tab(link))
            add("Копировать адрес ссылки", lambda: QApplication.clipboard().setText(link))
            started = True
        if is_image:
            if started:
                menu.addSeparator()
            add("Открыть изображение в новой вкладке", lambda: browser.add_tab(media_url))
            add("Сохранить изображение как…", page_action(W.DownloadImageToDisk))
            add("Копировать изображение", page_action(W.CopyImageToClipboard))
            started = True
        if started:
            menu.addSeparator()
        history = self.history()
        add("Назад", self.back, history.canGoBack(), "Alt+←")
        add("Вперёд", self.forward, history.canGoForward(), "Alt+→")
        add("Перезагрузить", self.reload, True, "Ctrl+R")
        menu.addSeparator()
        add("Сохранить как…", lambda: browser.save_page(self), True, "Ctrl+S")
        add("Печать…", lambda: browser.print_page(self), True, "Ctrl+P")
        menu.addSeparator()
        add("Просмотр кода страницы", lambda: browser.view_source(self), True, "Ctrl+U")
        add("Просмотреть код (редактор)", lambda: browser.open_editor_at(self, pos), True, "F12")
        menu.aboutToHide.connect(menu.deleteLater)
        menu.popup(event.globalPos())


class WindowButton(QAbstractButton):
    """Кнопка управления окном в своей полосе заголовка: свернуть, развернуть, закрыть."""

    BG = QColor("#1a1a1a")
    HOVER = QColor("#2e2e2e")
    PRESSED = QColor("#3d3d3d")
    CLOSE_HOVER = QColor("#e81123")
    CLOSE_PRESSED = QColor("#b30f1f")

    def __init__(self, kind, parent=None):
        super().__init__(parent)
        self.kind = kind  # "min" | "max" | "close"
        self.maximized = False
        self._hover = False
        self.setFixedSize(46, 34)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self.pressed.connect(self.update)
        self.released.connect(self.update)

    def set_maximized(self, value):
        value = bool(value)
        if self.maximized != value or not self.toolTip():
            self.maximized = value
            self.setToolTip("Восстановить" if value else "Развернуть")
            self.update()

    def enterEvent(self, event):
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def _bg(self):
        if self.kind == "close":
            if self.isDown():
                return self.CLOSE_PRESSED
            return self.CLOSE_HOVER if self._hover else self.BG
        if self.isDown():
            return self.PRESSED
        return self.HOVER if self._hover else self.BG

    def paintEvent(self, _event):
        p = QPainter(self)
        p.fillRect(self.rect(), self._bg())
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        pen = QPen(QColor("#ffffff"), 1.1)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)

        cx, cy = self.width() / 2.0, self.height() / 2.0
        if self.kind == "min":
            p.drawLine(QPointF(cx - 5, cy), QPointF(cx + 5, cy))
        elif self.kind == "max" and not self.maximized:
            p.drawRect(QRectF(cx - 5, cy - 5, 10, 10))
        elif self.kind == "max":
            # «Восстановить»: два наложенных квадрата, передний перекрывает задний
            size, off = 8.4, 2.4
            left = cx - (size + off) / 2.0
            top = cy - (size + off) / 2.0
            p.drawRect(QRectF(left + off, top, size, size))
            front = QRectF(left, top + off, size, size)
            p.fillRect(front, self._bg())
            p.drawRect(front)
        else:
            p.drawLine(QPointF(cx - 5, cy - 5), QPointF(cx + 5, cy + 5))
            p.drawLine(QPointF(cx - 5, cy + 5), QPointF(cx + 5, cy - 5))


class TitleBar(QWidget):
    """Своя полоса заголовка окна вместо системной рамки: значок и имя surf слева,
    кнопки «свернуть», «развернуть/восстановить» и «закрыть» справа."""

    HEIGHT = 34

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self._drag_origin = None
        self._drag_win = None
        self.setFixedHeight(self.HEIGHT)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 0, 0, 0)
        lay.setSpacing(8)

        icon = QLabel(self)
        icon.setFixedSize(18, 18)
        icon.setPixmap(make_icon().pixmap(QSize(18, 18)))
        lay.addWidget(icon)

        title = QLabel("surf", self)
        title.setStyleSheet("color: #c9d4e3; font-size: 12px;")
        lay.addWidget(title)
        lay.addStretch(1)

        self.min_button = WindowButton("min", self)
        self.min_button.setToolTip("Свернуть")
        self.min_button.clicked.connect(lambda: window.showMinimized())
        self.max_button = WindowButton("max", self)
        self.max_button.clicked.connect(self.toggle_maximized)
        self.close_button = WindowButton("close", self)
        self.close_button.setToolTip("Закрыть")
        self.close_button.clicked.connect(window.close)
        for btn in (self.min_button, self.max_button, self.close_button):
            lay.addWidget(btn)
        self.sync_state()

    def sync_state(self):
        self.max_button.set_maximized(self.window.isMaximized())

    def toggle_maximized(self):
        if self.window.isMaximized():
            self.window.showNormal()
        else:
            self.window.showMaximized()

    def paintEvent(self, _event):
        QPainter(self).fillRect(self.rect(), WindowButton.BG)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_origin = event.globalPosition().toPoint()
            self._drag_win = self.window.pos()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_origin is None or not (event.buttons() & Qt.MouseButton.LeftButton):
            return
        if (event.globalPosition().toPoint() - self._drag_origin).manhattanLength() < \
                QApplication.startDragDistance():
            return
        origin = self._drag_origin
        self._drag_origin = None
        handle = self.window.windowHandle()
        if handle is not None and handle.startSystemMove():
            return
        w = self.window
        if w.isMaximized():
            ratio = (event.globalPosition().x() - w.x()) / max(1, w.width())
            w.showNormal()
            w.move(int(event.globalPosition().x() - w.width() * ratio),
                   int(event.globalPosition().y() - self.HEIGHT / 2))
            self._drag_origin = event.globalPosition().toPoint()
            self._drag_win = w.pos()
            return
        w.move(self._drag_win + (event.globalPosition().toPoint() - origin))

    def mouseReleaseEvent(self, event):
        self._drag_origin = None
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.toggle_maximized()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)


class Surf(QMainWindow):
    def __init__(self, startup_urls=None):
        super().__init__()
        self.setWindowTitle("surf")
        self.resize(1280, 820)
        # Системную рамку убираем: полосу заголовка и кнопки окна рисуем сами
        self.setWindowFlags(self.windowFlags() | Qt.WindowType.FramelessWindowHint)
        self.shortcuts = load_shortcuts()
        self.settings = load_settings()
        self.vault = Vault(self)
        self._notices = {}
        self._pending_save = {}
        self._next_save_path = None
        self._devtools = None

        # Загрузки (окно создаётся при первом открытии — быстрее запуск)
        get_profile().downloadRequested.connect(self.on_download_requested)
        self._downloads_dialog = None

        # Режим ИИ и голосовой ввод
        self.ai_history = []
        self.ai_busy = False
        self.ai_partial = ""
        self._voice = None
        self._ai_was_visible = False
        self.ai = AIClient(self)
        self.ai.chunk.connect(self._on_ai_chunk)
        self.ai.chat_done.connect(self._on_ai_done)
        self.ai.chat_failed.connect(self._on_ai_failed)
        self._lock_timer = QTimer(self)
        self._lock_timer.timeout.connect(
            lambda: self.vault.check_autolock(int(self.settings.get("vault_autolock_min", 15))))
        self._lock_timer.start(20000)

        # surf search
        self._search_jobs = {}
        self._search_seq = 0
        self.search = SearchFetcher(self)
        self.search.done.connect(self._on_search_done)
        self._captcha = None
        self.search.challenge.connect(self._show_challenge)
        self.search.challenge_over.connect(self._close_challenge)

        self.tabs = Tabs()
        self.tabs.tab_bar.closeRequested.connect(self.close_tab)
        self.tabs.currentChanged.connect(self.on_tab_changed)
        self.tabs.tab_bar.newTabRequested.connect(lambda: self.add_tab())
        self.notice = NoticeBar()
        central = QWidget()
        central_lay = QVBoxLayout(central)
        central_lay.setContentsMargins(0, 0, 0, 0)
        central_lay.setSpacing(0)
        central_lay.addWidget(self.notice)
        central_lay.addWidget(self.tabs, 1)
        self.setCentralWidget(central)

        toolbar = QToolBar()
        toolbar.setMovable(False)
        self.addToolBar(toolbar)
        self.toolbar = toolbar

        # Своя полоса заголовка вместо системной рамки окна
        self.title_bar = TitleBar(self)
        self.setMenuWidget(self.title_bar)

        self._window_fs = False    # F11 — весь браузер на весь экран
        self._content_fs = False   # видео/страница запросила полный экран
        self._was_maximized = False

        for text, tip, fn in [
            ("‹", "Назад", lambda: self.current_view().back()),
            ("›", "Вперёд", lambda: self.current_view().forward()),
            ("⟳", "Обновить", lambda: self.current_view().reload()),
            ("⌂", "Домой", self.go_home),
        ]:
            act = QAction(text, self)
            act.setToolTip(tip)
            act.triggered.connect(fn)
            toolbar.addAction(act)

        self.url_bar = QLineEdit()
        self.url_bar.setPlaceholderText("Введите адрес или поисковый запрос")
        self.url_bar.returnPressed.connect(self.load_url)
        toolbar.addWidget(self.url_bar)
        self.site_action = QAction(lock_icon(), "Настройки сайта и разрешения", self)
        self.site_action.triggered.connect(lambda _c=False: self.open_site_info())
        self.url_bar.addAction(self.site_action, QLineEdit.ActionPosition.LeadingPosition)
        self.aimode_action = QAction(spark_icon(False), "Режим ИИ: отправлять вопрос ИИ вместо поиска", self)
        self.aimode_action.setCheckable(True)
        self.aimode_action.toggled.connect(self.set_ai_mode)
        self.url_bar.addAction(self.aimode_action, QLineEdit.ActionPosition.TrailingPosition)

        mic_act = QAction("🎤", self)
        mic_act.setToolTip("Голосовой поиск (Ctrl+Shift+M)")
        mic_act.triggered.connect(lambda: self.start_voice("search"))
        toolbar.addAction(mic_act)

        ai_act = QAction("✨", self)
        ai_act.setToolTip("Режим ИИ (Ctrl+I)")
        ai_act.triggered.connect(self.toggle_ai_panel)
        toolbar.addAction(ai_act)

        vault_act = QAction("🔑", self)
        vault_act.setToolTip("Менеджер паролей (Ctrl+Shift+P)")
        vault_act.triggered.connect(lambda _c=False: self.open_vault_manager())
        toolbar.addAction(vault_act)

        toolbar.addWidget(self._build_translate_button())

        downloads_act = QAction("⬇", self)
        downloads_act.setToolTip("Загрузки (Ctrl+J)")
        downloads_act.triggered.connect(self.show_downloads)
        toolbar.addAction(downloads_act)

        settings_act = QAction("⚙", self)
        settings_act.setToolTip("Настройки")
        settings_act.triggered.connect(lambda _c=False: self.open_settings())
        toolbar.addAction(settings_act)

        QShortcut(QKeySequence("Ctrl+T"), self, activated=lambda: self.add_tab())
        QShortcut(QKeySequence("Ctrl+W"), self,
                  activated=lambda: self.close_tab(self.tabs.currentIndex()))
        QShortcut(QKeySequence("Ctrl+L"), self, activated=self.focus_url_bar)
        QShortcut(QKeySequence("F5"), self, activated=lambda: self.current_view().reload())
        QShortcut(QKeySequence("F11"), self, activated=self.toggle_window_fullscreen)
        QShortcut(QKeySequence("Ctrl+J"), self, activated=self.show_downloads)
        QShortcut(QKeySequence("Ctrl+I"), self, activated=self.toggle_ai_panel)
        QShortcut(QKeySequence("Alt+Left"), self, activated=lambda: self.current_view().back())
        QShortcut(QKeySequence("Alt+Right"), self, activated=lambda: self.current_view().forward())
        QShortcut(QKeySequence("Ctrl+R"), self, activated=lambda: self.current_view().reload())
        QShortcut(QKeySequence("Ctrl+U"), self, activated=lambda: self.view_source(self.current_view()))
        QShortcut(QKeySequence("F12"), self, activated=self.toggle_editor)
        QShortcut(QKeySequence("Ctrl+S"), self, activated=lambda: self.save_page(self.current_view()))
        QShortcut(QKeySequence("Ctrl+P"), self, activated=lambda: self.print_page(self.current_view()))
        QShortcut(QKeySequence("Ctrl+Shift+P"), self, activated=self.open_vault_manager)
        self.set_ai_mode(self.settings.get("ai_mode", False))
        QShortcut(QKeySequence("Ctrl+Shift+M"), self, activated=lambda: self.start_voice("search"))
        # Esc выходит из полноэкранного режима F11 (включается только в нём,
        # чтобы не мешать Esc на сайтах)
        self.esc_shortcut = QShortcut(QKeySequence("Esc"), self,
                                      activated=self.exit_window_fullscreen)
        self.esc_shortcut.setEnabled(False)

        self.add_tab()
        if startup_urls:
            first = startup_urls[0]
            if first is not None and first.isValid():
                self.current_view().setUrl(first)
            for url in startup_urls[1:]:
                self.add_tab(url=url)
        self._setup_auto_cookie_timer()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange and hasattr(self, "title_bar"):
            self.title_bar.sync_state()

    def nativeEvent(self, event_type, message):
        # Рамка окна своя, поэтому растягивание за края и перетаскивание за полосу
        # заголовка (с привязкой к краям экрана) отдаём Windows через WM_NCHITTEST.
        if sys.platform == "win32" and event_type == b"windows_generic_MSG" and not self.isFullScreen():
            from ctypes import wintypes
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == 0x0084:  # WM_NCHITTEST
                x = ctypes.c_short(msg.lParam & 0xFFFF).value
                y = ctypes.c_short((msg.lParam >> 16) & 0xFFFF).value
                hit = self._hit_test(self.mapFromGlobal(QPoint(x, y)))
                if hit is not None:
                    return True, hit
        # super().nativeEvent() в PyQt6 на Windows падает с access violation — необработанные
        # сообщения просто пропускаем дальше (False, 0 = обработать стандартно)
        return False, 0

    def _hit_test(self, pos):
        """Код WM_NCHITTEST для краёв окна и полосы заголовка; None — обычная область."""
        w, h = self.width(), self.height()
        x, y = pos.x(), pos.y()
        if not self.isMaximized():
            border = 6
            left, right = x < border, x >= w - border
            top, bottom = y < border, y >= h - border
            if top and left:
                return 13  # HTTOPLEFT
            if top and right:
                return 14  # HTTOPRIGHT
            if bottom and left:
                return 16  # HTBOTTOMLEFT
            if bottom and right:
                return 17  # HTBOTTOMRIGHT
            if left:
                return 10  # HTLEFT
            if right:
                return 11  # HTRIGHT
            if top:
                return 12  # HTTOP
            if bottom:
                return 15  # HTBOTTOM
        bar = getattr(self, "title_bar", None)
        if bar is not None and bar.isVisible():
            local = bar.mapFrom(self, pos)
            if bar.rect().contains(local):
                if isinstance(bar.childAt(local), WindowButton):
                    return 1  # HTCLIENT — кнопку нажимает Qt
                return 2  # HTCAPTION — перетаскивание и двойной клик средствами системы
        return None

    # ---------- режим ИИ ----------
    def _ensure_ai_panel(self):
        """Создаёт панель ИИ при первом открытии — не тратит запуск и память впустую."""
        if getattr(self, "ai_dock", None) is not None:
            return
        self._ai_loaded = False
        self._ai_need_focus = False
        self._ai_pending_js = []
        self.ai_view = WebView(self)
        self.ai_view.setMinimumWidth(340)
        self.ai_view.loadFinished.connect(self._on_ai_loaded)
        dock = QDockWidget("ИИ", self)
        dock.setObjectName("aiDock")
        dock.setWidget(self.ai_view)
        dock.setTitleBarWidget(QWidget())  # свой заголовок рисует сама панель
        dock.setFeatures(QDockWidget.DockWidgetFeature.NoDockWidgetFeatures)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, dock)
        dock.hide()
        self.ai_dock = dock
        self.ai_view.setHtml(AI_HTML)

    def _on_ai_loaded(self, _ok):
        self._ai_loaded = True
        self.ai_push_state()
        pending, self._ai_pending_js = self._ai_pending_js, []
        for fn, args in pending:
            self.ai_call(fn, *args)
        if self._ai_need_focus:
            self._ai_need_focus = False
            self._focus_ai_input()

    def _focus_ai_input(self):
        try:
            self.ai_view.page().runJavaScript("document.getElementById('inp').focus()")
        except (RuntimeError, AttributeError):
            pass

    def ai_call(self, fn, *args):
        """Вызвать JS-функцию в панели ИИ."""
        if not hasattr(self, "ai_view"):
            return
        if not getattr(self, "_ai_loaded", False):
            self._ai_pending_js.append((fn, args))
            return
        literals = ", ".join(json.dumps(a, ensure_ascii=False) for a in args)
        literals = literals.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
        try:
            self.ai_view.page().runJavaScript("%s(%s)" % (fn, literals))
        except RuntimeError:
            pass

    def ai_push_state(self):
        if not hasattr(self, "ai_view") or not getattr(self, "_ai_loaded", False):
            return
        cfg = ai_config(self.settings)
        configured = bool(cfg["key"] and cfg["base"] and cfg["model"])
        self.ai_call("aiInit", {"configured": configured, "model": cfg["model"],
                                "winter": bool(self.settings.get("winter", False))})

    def show_ai_panel(self):
        self._ensure_ai_panel()
        if not self.ai_dock.isVisible():
            self.ai_dock.show()
            self.resizeDocks([self.ai_dock], [430], Qt.Orientation.Horizontal)
        if getattr(self, "_ai_loaded", False):
            self.ai_push_state()
            self._focus_ai_input()
        else:
            self._ai_need_focus = True

    def toggle_ai_panel(self):
        dock = getattr(self, "ai_dock", None)
        if dock is not None and dock.isVisible():
            dock.hide()
        else:
            self.show_ai_panel()

    def handle_ai_url(self, url):
        q = QUrlQuery(url)

        def get(key):
            return q.queryItemValue(key, QUrl.ComponentFormattingOption.FullyDecoded)

        action = url.host()
        if action == "ai-send":
            self.ai_send(get("text"))
        elif action == "ai-stop":
            self.ai.cancel()
        elif action == "ai-new":
            self.ai_new_chat()
        elif action == "ai-page":
            self.ai_page_action(get("mode"))
        elif action == "ai-voice":
            self.start_voice("ai")
        elif action == "ai-settings":
            self.open_settings()
        elif action == "ai-close":
            dock = getattr(self, "ai_dock", None)
            if dock is not None:
                dock.hide()
        elif action == "ai-copy":
            QApplication.clipboard().setText(get("text"))
        elif action == "ai-open":
            link = get("url")
            if link.startswith(("http://", "https://")):
                self.add_tab(link)

    def ai_send(self, text, context=None, display=None):
        text = (text or "").strip()
        if not text or self.ai_busy:
            return
        self.show_ai_panel()
        cfg = ai_config(self.settings)
        if not (cfg["key"] and cfg["base"] and cfg["model"]):
            self.ai_call("showError", "Сначала добавьте бесплатный API-ключ в настройках "
                                      "(кнопка ⚙ в заголовке этой панели).")
            return
        content = text if not context else "%s\n\n---\n%s" % (text, context)
        self.ai_history.append({"role": "user", "content": content})
        while len(self.ai_history) > 10 or (
                len(self.ai_history) > 1 and sum(len(m["content"]) for m in self.ai_history) > 30000):
            self.ai_history.pop(0)
        messages = [{"role": "system", "content": AI_SYSTEM_PROMPT}] + self.ai_history
        self.ai_call("addUser", display or text)
        self.ai_call("startAssistant")
        self.ai_busy = True
        self.ai_partial = ""
        self.ai.chat(messages)

    def _on_ai_chunk(self, text):
        self.ai_partial += text
        self.ai_call("delta", text)

    def _on_ai_done(self):
        if self.ai_partial.strip():
            self.ai_history.append({"role": "assistant", "content": self.ai_partial})
        elif self.ai_history and self.ai_history[-1]["role"] == "user":
            self.ai_history.pop()
        self.ai_busy = False
        self.ai_call("finishAssistant")

    def _on_ai_failed(self, message):
        if self.ai_partial.strip():
            self.ai_history.append({"role": "assistant", "content": self.ai_partial})
        elif self.ai_history and self.ai_history[-1]["role"] == "user":
            self.ai_history.pop()
        self.ai_busy = False
        self.ai_call("showError", message)

    def ai_new_chat(self):
        if self.ai_busy:
            self.ai.cancel()
        self.ai_history = []
        self.ai_partial = ""
        self.ai_call("clearChat")

    def ai_page_action(self, mode):
        view = self.current_view()
        url = view.url().toString()
        self.show_ai_panel()
        if not url.startswith(("http://", "https://")):
            self.ai_call("showError", "Откройте страницу сайта, а потом попросите ИИ рассказать о ней.")
            return
        prompts = {
            "summary": ("Сделай краткое содержание этой страницы: главная мысль и 5–7 пунктов.",
                        "📄 Кратко о странице"),
            "translate": ("Переведи основной текст этой страницы на русский язык, сохрани структуру.",
                          "🌐 Перевести страницу"),
            "explain": ("Объясни простыми словами, о чём эта страница и что на ней важно.",
                        "💡 Объяснить просто"),
        }
        prompt, label = prompts.get(mode, prompts["summary"])
        title = view.title()

        def got(text):
            ctx = "Страница: %s\nАдрес: %s\n\nТекст страницы:\n%s" % (
                title, url, (text or "")[:PAGE_CONTEXT_CHARS])
            self.ai_send(prompt, context=ctx, display=label)

        view.page().toPlainText(got)

    def ai_ask_selection(self, text):
        short = text[:150] + ("…" if len(text) > 150 else "")
        self.show_ai_panel()
        self.ai_send("Объясни простыми словами и при необходимости переведи на русский:\n\n" + text[:4000],
                     display="Выделенное: «%s»" % short)

    # ---------- голосовой ввод ----------
    def search_text(self, text):
        self.run_search(text)

    def start_voice(self, target="search"):
        if self._voice is not None:
            return
        if not voice_config(self.settings)["key"]:
            answer = QMessageBox.question(
                self, "Голосовой ввод",
                "Для голосового ввода нужен бесплатный ключ Groq (тот же, что для режима ИИ).\n\n"
                "Открыть настройки?")
            if answer == QMessageBox.StandardButton.Yes:
                self.open_settings()
            return
        recorder = VoiceRecorder(self)
        dialog = VoiceDialog(self, recorder)
        self._voice = (recorder, dialog, target)
        recorder.recorded.connect(self._voice_recorded)
        recorder.failed.connect(self._voice_failed)
        dialog.rejected.connect(self._voice_cancelled)
        dialog.show()
        recorder.start()

    def _voice_close(self):
        if self._voice is None:
            return
        recorder, dialog, target = self._voice
        self._voice = None
        try:
            dialog.rejected.disconnect(self._voice_cancelled)
        except TypeError:
            pass
        dialog.hide()
        dialog.deleteLater()
        recorder.deleteLater()
        return target

    def _voice_cancelled(self):
        if self._voice is not None:
            self._voice[0].cancel()
            self._voice = None

    def _voice_recorded(self, wav):
        if self._voice is None:
            return
        self._voice[1].show_processing()
        self.ai.transcribe(wav, self._voice_text, self._voice_error)

    def _voice_text(self, text):
        target = self._voice_close()
        if target is None:
            return
        if not text:
            QMessageBox.information(self, "Голосовой ввод", "Не удалось разобрать речь. Попробуйте ещё раз.")
        elif target == "ai":
            self.show_ai_panel()
            self.ai_send(text)
        else:
            self.search_text(text)

    def _voice_error(self, message):
        self._voice_close()
        QMessageBox.warning(self, "Голосовой ввод", message)

    def _voice_failed(self, message):
        self._voice_error(message)

    # ---------- поиск ----------
    def search_engine(self):
        engine = self.settings.get("search_engine", "google")
        return engine if engine in ("google", "surf") else "google"

    def set_engine(self, engine):
        engine = engine if engine in ("google", "surf") else "google"
        self.settings["search_engine"] = engine
        save_settings(self.settings)
        js = "if (window.setEngine) { setEngine(%s); }" % json.dumps(engine)
        for i in range(self.tabs.count()):
            self.tabs.widget(i).page().runJavaScript(js)

    def run_search(self, text, view=None):
        """Искать выбранной поисковой системой (Google или surf search)."""
        text = (text or "").strip()
        if not text:
            return
        view = view or self.current_view()
        if self.search_engine() == "surf":
            self.surf_search(text, view)
        else:
            view.setUrl(QUrl(SEARCH_URL + quote_plus(text)))

    def surf_search(self, query, view=None):
        query = (query or "").strip()
        if not query:
            return
        view = view or self.current_view()
        base = QUrl("https://surf.search/?" + urlencode({"q": query}))
        view.setHtml(build_results_html(query, bool(self.settings.get("winter", False))), base)
        self._search_seq += 1
        self._search_jobs[self._search_seq] = (view, query)
        self.search.fetch(self._search_seq, query)

    def _on_title(self, view, title):
        if title.startswith("surf-fill:") and view.url().host() == "surf.search":
            # страницу результатов открыли кнопкой «Назад»: подгружаем результаты заново
            query = title[len("surf-fill:"):]
            view.page().runJavaScript("document.title = QUERY + ' — surf search'")
            self.surf_fill(query, view)
            return
        try:
            self.tabs.setTabText(
                self.tabs.indexOf(view),
                (title[:22] + "…") if len(title) > 22 else (title or "Новая вкладка"),
            )
        except RuntimeError:
            pass

    def _show_challenge(self, page):
        self._close_challenge()
        dlg = CaptchaDialog(self, page)
        dlg.rejected.connect(self.search.abandon_challenge)
        self._captcha = dlg
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()

    def _close_challenge(self):
        dlg, self._captcha = self._captcha, None
        if dlg is None:
            return
        try:
            dlg.rejected.disconnect(self.search.abandon_challenge)
        except TypeError:
            pass
        dlg.close()
        dlg.deleteLater()

    def surf_fill(self, query, view):
        """Страница результатов восстановлена кнопкой «Назад»: просто подгрузить результаты."""
        query = (query or "").strip()
        if query:
            self._search_seq += 1
            self._search_jobs[self._search_seq] = (view, query)
            self.search.fetch(self._search_seq, query)

    def _on_search_done(self, job_id, data):
        view, query = self._search_jobs.pop(job_id, (None, ""))
        if view is None:
            return
        literal = json.dumps(data, ensure_ascii=False)
        literal = literal.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
        wanted = json.dumps(query, ensure_ascii=False)
        wanted = wanted.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
        try:
            # Страница могла ещё не догрузиться или быть уже другой: вставляем только в страницу этого запроса
            view.page().runJavaScript(
                "(function r(n){ if (window.setResults && window.QUERY === %s) { setResults(%s); }"
                " else if (n < 60) { setTimeout(function(){ r(n + 1); }, 80); } })(0)" % (wanted, literal))
        except RuntimeError:  # вкладку закрыли
            pass

    # ---------- настройки и главная страница ----------
    def set_setting(self, key, value):
        self.settings[key] = value
        save_settings(self.settings)

    # ---------- приватность ----------
    def set_privacy(self, key, on):
        self.settings[key] = bool(on)
        save_settings(self.settings)
        self.apply_privacy_settings()

    def set_privacy_value(self, key, value):
        self.settings[key] = value
        save_settings(self.settings)
        self.apply_privacy_settings()

    def apply_privacy_settings(self):
        """Применяет настройки приватности к профилю и всем открытым вкладкам."""
        set_active_settings(self.settings)
        try:
            apply_profile_privacy(get_profile())
        except Exception:
            pass
        for i in range(self.tabs.count()):
            self.apply_page_privacy(self.tabs.widget(i))
        if hasattr(self, "ai_view"):
            self.apply_page_privacy(self.ai_view)
        self._setup_auto_cookie_timer()

    def apply_page_privacy(self, view):
        """Настройки, которые действуют на сайтах, но не на главной странице surf."""
        try:
            page = view.page()
            ws = page.settings() if page is not None else None
            if ws is None:
                return
            url = view.url()
            web = url.scheme() in ("http", "https")
            block_js = bool(self.settings.get("privacy_block_js", False))
            block_images = bool(self.settings.get("privacy_block_images", False))
            state = (web, block_js, block_images)
            if getattr(view, "_surf_privacy_state", None) == state:
                return
            A = QWebEngineSettings.WebAttribute
            ws.setAttribute(A.JavascriptEnabled, not (web and block_js))
            ws.setAttribute(A.AutoLoadImages, not (web and block_images))
            view._surf_privacy_state = state
        except (RuntimeError, AttributeError):
            pass

    def clear_privacy_data(self, wipe=False):
        """Очищает куки, кэш и историю; при wipe=True профиль стирается при следующем запуске."""
        try:
            profile = get_profile()
            store = profile.cookieStore()
            if store is not None:
                store.deleteAllCookies()
            profile.clearHttpCache()
            profile.clearAllVisitedLinks()
        except Exception:
            pass
        if wipe:
            try:
                DATA_DIR.mkdir(parents=True, exist_ok=True)
                WIPE_FLAG.write_text("1", encoding="utf-8")
            except OSError:
                pass

    def clear_cookies_now(self, extras=False):
        """Удаляет все cookies (и при extras=True кэш и историю)."""
        try:
            profile = get_profile()
            store = profile.cookieStore()
            if store is not None:
                store.deleteAllCookies()
                if extras:
                    store.deleteSessionCookies()
            if extras:
                profile.clearHttpCache()
                profile.clearAllVisitedLinks()
        except Exception:
            pass

    def _setup_auto_cookie_timer(self):
        if not hasattr(self, "_auto_cookie_timer"):
            self._auto_cookie_timer = QTimer(self)
            self._auto_cookie_timer.timeout.connect(self._auto_cookie_clean_tick)
        self._auto_cookie_timer.stop()
        if not bool(self.settings.get("auto_cookie_clean_enabled", False)):
            return
        try:
            minutes = int(self.settings.get("auto_cookie_clean_minutes", 30) or 0)
        except (TypeError, ValueError):
            minutes = 30
        if minutes > 0:
            self._auto_cookie_timer.start(minutes * 60 * 1000)

    def _auto_cookie_clean_tick(self):
        if not bool(self.settings.get("auto_cookie_clean_enabled", False)):
            self._auto_cookie_timer.stop()
            return
        self.clear_cookies_now(extras=bool(self.settings.get("auto_cookie_clean_extras", False)))

    def apply_privacy_preset(self, balance=False):
        preset = PRIVACY_BALANCE_PRESET if balance else PRIVACY_PRESET
        for k, v in preset.items():
            self.settings[k] = v
        save_settings(self.settings)
        self.apply_privacy_settings()

    def closeEvent(self, event):
        try:
            if bool(self.settings.get("auto_cookie_clean_enabled", False)):
                try:
                    auto_minutes = int(self.settings.get("auto_cookie_clean_minutes", 30) or 0)
                except (TypeError, ValueError):
                    auto_minutes = 30
                if auto_minutes <= 0:
                    self.clear_cookies_now(extras=bool(self.settings.get("auto_cookie_clean_extras", False)))
            if (self.settings.get("privacy_clean_exit", False)
                    or self.settings.get("privacy_wipe_exit", False)):
                self.clear_privacy_data(wipe=bool(self.settings.get("privacy_wipe_exit", False)))
        except Exception:
            pass
        super().closeEvent(event)

    def home_extra(self):
        s = self.settings
        bg = {"type": s.get("bg_type", "none"), "value": s.get("bg_value", ""), "dim": int(s.get("bg_dim", 25))}
        if bg["type"] == "file" and not (BG_DIR / bg["value"]).exists():
            bg["type"], bg["value"] = "none", ""
        return {"tz": s.get("timezone", ""), "hour12": bool(s.get("hour12", False)),
                "bg": bg, "aimode": bool(s.get("ai_mode", False))}

    def is_home_url(self, qurl):
        s = qurl.toString()
        return s in ("", "about:blank") or s.startswith("data:") or s.startswith(BG_URL_PREFIX)

    def apply_home_settings(self):
        for i in range(self.tabs.count()):
            view = self.tabs.widget(i)
            if self.is_home_url(view.url()):
                self.render_home(view)

    def _run_on_home_tabs(self, js):
        for i in range(self.tabs.count()):
            view = self.tabs.widget(i)
            if self.is_home_url(view.url()):
                view.page().runJavaScript(js)

    def set_background(self, typ, value=""):
        old_type, old_value = self.settings.get("bg_type", "none"), self.settings.get("bg_value", "")
        self.settings["bg_type"], self.settings["bg_value"] = typ, value
        save_settings(self.settings)
        if old_type == "file" and old_value and (typ != "file" or value != old_value):
            try:
                (BG_DIR / old_value).unlink()
            except OSError:
                pass
        self.apply_home_settings()

    def choose_background_file(self, parent):
        path, _ = QFileDialog.getOpenFileName(
            parent, "Выберите фото или видео", str(Path.home()),
            "Фото и видео (*.jpg *.jpeg *.png *.webp *.gif *.webm *.ogv *.mp4);;Все файлы (*)")
        if not path:
            return ""
        ext = Path(path).suffix.lower()
        if ext not in (".jpg", ".jpeg", ".png", ".webp", ".gif", ".webm", ".ogv", ".mp4"):
            QMessageBox.warning(parent, "Фон", "Этот тип файла не поддерживается.")
            return ""
        try:
            BG_DIR.mkdir(parents=True, exist_ok=True)
            name = "bg_%d%s" % (int(time.time()), ext)
            shutil.copy2(path, BG_DIR / name)
        except OSError as e:
            QMessageBox.warning(parent, "Фон", "Не удалось скопировать файл: %s" % e)
            return ""
        return name

    def set_bg_dim(self, value):
        self.settings["bg_dim"] = int(value)
        save_settings(self.settings)
        self._run_on_home_tabs("if (window.setDim) { setDim(%d); }" % int(value))

    def set_timezone(self, tz):
        self.set_setting("timezone", tz)
        self._run_on_home_tabs("if (window.setClock) { setClock(%s, %s); }" % (
            json.dumps(tz), "true" if self.settings.get("hour12") else "false"))

    def set_hour12(self, on):
        self.set_setting("hour12", bool(on))
        self._run_on_home_tabs("if (window.setClock) { setClock(%s, %s); }" % (
            json.dumps(self.settings.get("timezone", "")), "true" if on else "false"))

    def set_ai_mode(self, on):
        on = bool(on)
        self.set_setting("ai_mode", on)
        self.aimode_action.blockSignals(True)
        self.aimode_action.setChecked(on)
        self.aimode_action.blockSignals(False)
        self.aimode_action.setIcon(spark_icon(on))
        self.url_bar.setPlaceholderText("Задайте вопрос ИИ…" if on else "Введите адрес или поисковый запрос")
        self._run_on_home_tabs("if (window.setAiMode) { setAiMode(%s, false); }" % ("true" if on else "false"))

    # ---------- уведомления над страницей ----------
    def queue_notice(self, view, kind, text, buttons, icon="🔔", key=None):
        items = self._notices.setdefault(id(view), [])
        items[:] = [n for n in items if not (n["kind"] == kind and n.get("key") == key)]
        items.append({"view": view, "kind": kind, "key": key, "icon": icon, "text": text, "buttons": buttons})
        self.refresh_notice()

    def _remove_notice(self, notice):
        items = self._notices.get(id(notice["view"]), [])
        if notice in items:
            items.remove(notice)

    def _notice_action(self, notice, callback):
        def run():
            self._remove_notice(notice)
            try:
                callback()
            finally:
                self.refresh_notice()
        return run

    def refresh_notice(self):
        view = self.current_view()
        items = self._notices.get(id(view), []) if view is not None else []
        if not items:
            self.notice.hide()
            return
        n = items[0]
        buttons = [(label, self._notice_action(n, cb), primary) for label, cb, primary in n["buttons"]]
        self.notice.show_notice(n["icon"], n["text"], buttons, lambda: (self._remove_notice(n), self.refresh_notice()))

    def clear_notices(self, view, kinds):
        items = self._notices.get(id(view), [])
        items[:] = [n for n in items if n["kind"] not in kinds]
        if view is self.current_view():
            self.refresh_notice()

    def _on_load_started(self, view):
        self.apply_page_privacy(view)
        self.clear_notices(view, ("fill", "permission", "save"))
        dock = getattr(self, "editor_dock", None)
        if view is self.current_view() and dock is not None and dock.isVisible():
            self.editor.on_page_reset()

    def _on_load_finished(self, view, ok):
        pend = self._pending_save.pop(id(view), None)
        if not pend or not ok or time.monotonic() - pend["t"] > 90:
            return
        existing = None
        if self.vault.is_unlocked():
            existing = next((e for e in self.vault.find(pend["host"])
                             if e.get("username") == pend["username"]), None)
            if existing and existing["password"] == pend["password"]:
                return
        update = existing is not None
        who = (" (логин: %s)" % pend["username"]) if pend["username"] else ""
        text = ("Обновить сохранённый пароль для %s?" if update else "Сохранить пароль для %s?") % pend["host"] + who
        buttons = [("Обновить" if update else "Сохранить", lambda: self.save_login(pend), True),
                   ("Не сейчас", lambda: None, False),
                   ("Никогда для этого сайта", lambda: self.never_save(pend["host"]), False)]
        self.queue_notice(view, "save", text, buttons, icon="🔑", key=pend["host"])

    def on_page_message(self, view, kind, data):
        if kind == "forms":
            self._on_forms(view, data)
        elif kind == "login":
            self._on_login_captured(view, data)
        elif kind == "pick":
            editor = getattr(self, "editor", None)
            if view is self.current_view() and editor is not None:
                editor.on_pick(data)

    def on_console(self, view, _level, message, line, _source):
        dock = getattr(self, "editor_dock", None)
        if view is self.current_view() and dock is not None and dock.isVisible():
            self.editor.append_console(message, line)

    # ---------- менеджер паролей ----------
    def _page_host(self, view):
        u = view.url()
        return norm_host(u.host()) if u.scheme() in ("http", "https") else ""

    def ensure_unlocked(self):
        if not Vault.available():
            QMessageBox.warning(self, "Менеджер паролей", CRYPTO_HELP)
            return False
        self.vault.touch()
        if self.vault.is_unlocked():
            return True
        VaultUnlockDialog(self, self.vault).exec()
        return self.vault.is_unlocked()

    def open_vault_manager(self):
        if self.ensure_unlocked():
            VaultManagerDialog(self, self.vault, self.copy_secret).exec()

    def copy_secret(self, text):
        cb = QApplication.clipboard()
        cb.setText(text)
        QTimer.singleShot(30000, lambda: cb.clear() if cb.text() == text else None)

    def _on_forms(self, view, _data):
        if not self.settings.get("vault_autofill", True) or not Vault.available() or not self.vault.exists():
            return
        host = self._page_host(view)
        if not host or (self.vault.is_unlocked() and not self.vault.find(host)):
            return
        self.queue_notice(view, "fill", "Войти на %s с помощью менеджера паролей?" % host,
                          [("Заполнить", lambda: self.autofill(view), True)], icon="🔑", key=host)

    def autofill(self, view):
        host = self._page_host(view)
        if not self.ensure_unlocked():
            return
        entries = self.vault.find(host)
        if not entries:
            QMessageBox.information(self, "Менеджер паролей", "Для %s нет сохранённых паролей." % host)
        elif len(entries) == 1:
            self.fill_entry(view, entries[0])
        else:
            menu = QMenu(self)
            for e in entries:
                act = menu.addAction(e.get("username") or "(без логина)")
                act.triggered.connect(lambda _=False, entry=e: self.fill_entry(view, entry))
            menu.exec(QCursor.pos())

    def fill_entry(self, view, entry):
        self.vault.touch()
        view.page().runJavaScript(FILL_JS % (js_literal(entry.get("username", "")), js_literal(entry["password"])))

    def _on_login_captured(self, view, data):
        if not self.settings.get("vault_offer_save", True) or not Vault.available():
            return
        host = self._page_host(view)
        password = data.get("password") or ""
        if not host or not password or host in self.settings.get("vault_never", []):
            return
        self._pending_save[id(view)] = {"host": host, "username": data.get("username", ""),
                                        "password": password, "t": time.monotonic()}

    def save_login(self, pend):
        if not self.ensure_unlocked():
            return
        existing = next((e for e in self.vault.find(pend["host"]) if e.get("username") == pend["username"]), None)
        if existing:
            self.vault.update(existing["id"], password=pend["password"])
        else:
            self.vault.add(pend["host"], pend["username"], pend["password"])

    def never_save(self, host):
        never = list(self.settings.get("vault_never", []))
        if host not in never:
            never.append(host)
        self.set_setting("vault_never", never)

    # ---------- разрешения сайтов ----------
    def on_permission_requested(self, view, perm):
        origin = perm.origin()
        host = origin.host() or origin.toString()
        if self.settings.get("privacy_auto_deny", False):
            perm.deny()
            self.queue_notice(view, "permission",
                              "%s: запрос доступа отклонён (приватность)" % host,
                              [("Настройки", lambda: self.open_settings("privacy"), False)],
                              icon="🛡", key=(host, str(perm.permissionType())))
            return
        icon, label = perm_info(perm.permissionType())
        self.queue_notice(view, "permission", "%s запрашивает доступ: %s" % (host, label.lower()),
                          [("Разрешить", perm.grant, True), ("Блокировать", perm.deny, False)],
                          icon=icon, key=(host, str(perm.permissionType())))

    def open_site_info(self):
        SitePermissionsPopup(self, self.current_view().url()).exec()

    # ---------- редактор кода и просмотр исходника ----------
    def _ensure_editor_dock(self):
        """Создаёт редактор при первом открытии, а не при каждом запуске браузера."""
        if getattr(self, "editor_dock", None) is not None:
            return
        self.editor = EditorPanel(self)
        dock = QDockWidget("Редактор кода — изменения временные", self)
        dock.setObjectName("editorDock")
        dock.setWidget(self.editor)
        dock.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetClosable)
        self.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, dock)
        dock.hide()
        self.editor_dock = dock

    def show_editor(self):
        self._ensure_editor_dock()
        if not self.editor_dock.isVisible():
            self.editor_dock.show()
            self.resizeDocks([self.editor_dock], [360], Qt.Orientation.Vertical)

    def toggle_editor(self):
        self._ensure_editor_dock()
        if self.editor_dock.isVisible():
            self.editor_dock.hide()
        else:
            self.show_editor()

    def open_editor_at(self, view, pos):
        self.show_editor()
        zoom = view.zoomFactor() or 1.0
        self.editor.select_at(int(pos.x() / zoom), int(pos.y() / zoom))

    def view_source(self, view):
        url = view.url()
        if url.scheme() not in ("http", "https"):
            QMessageBox.information(self, "Код страницы", "Исходный код можно посмотреть только у сайтов (http/https).")
            return
        self.add_tab("view-source:" + url.toString())

    def open_devtools(self):
        view = self.current_view()
        if self._devtools is None:
            self._devtools = QWebEngineView()
            self._devtools.setWindowTitle("Инструменты разработчика — surf")
            self._devtools.resize(1100, 700)
        view.page().setDevToolsPage(self._devtools.page())
        self._devtools.show()
        self._devtools.raise_()

    def search_in_new_tab(self, text):
        self.add_tab(blank=True)
        self.run_search(text)

    # ---------- сохранить страницу, печать ----------
    def _safe_name(self, title, default):
        name = (title or default).strip()[:60] or default
        for ch in '\\/:*?"<>|':
            name = name.replace(ch, "_")
        return name

    def save_page(self, view):
        name = self._safe_name(view.title(), "page")
        path, _ = QFileDialog.getSaveFileName(
            self, "Сохранить страницу как", str(Path(self.download_dir()) / (name + ".mhtml")),
            "Веб-архив MHTML (*.mhtml);;Страница HTML (*.html)")
        if path:
            self._next_save_path = path
            view.page().triggerAction(QWebEnginePage.WebAction.SavePage)

    def print_page(self, view):
        name = self._safe_name(view.title(), "page")
        path, _ = QFileDialog.getSaveFileName(
            self, "Печать в PDF", str(Path(self.download_dir()) / (name + ".pdf")), "PDF (*.pdf)")
        if not path:
            return
        page = view.page()

        def done(file_path, ok):
            try:
                page.pdfPrintingFinished.disconnect(done)
            except TypeError:
                pass
            buttons = [("Открыть", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(file_path)), True)] if ok else []
            self.queue_notice(view, "info", ("Страница сохранена в PDF" if ok else "Не удалось сохранить PDF"),
                              buttons, icon="🖨", key=file_path)

        page.pdfPrintingFinished.connect(done)
        page.printToPdf(path)

    # ---------- загрузки ----------
    def download_dir(self):
        return self.settings.get("download_dir") or default_download_dir()

    def on_download_requested(self, request):
        if request.isSavePageDownload() and self._next_save_path:
            target = Path(self._next_save_path)
            self._next_save_path = None
            request.setDownloadDirectory(str(target.parent))
            request.setDownloadFileName(target.name)
            if target.suffix.lower() in (".html", ".htm"):
                request.setSavePageFormat(QWebEngineDownloadRequest.SavePageFormat.SingleHtmlSaveFormat)
            request.accept()
            self.downloads_dialog.add_download(request)
            self.show_downloads()
            return
        folder = Path(self.download_dir())
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError:
            folder = Path(default_download_dir())
        name = unique_name(folder, request.downloadFileName() or "download")
        request.setDownloadDirectory(str(folder))
        request.setDownloadFileName(name)
        request.accept()
        self.downloads_dialog.add_download(request)
        self.show_downloads()

    @property
    def downloads_dialog(self):
        if getattr(self, "_downloads_dialog", None) is None:
            self._downloads_dialog = DownloadsDialog(self)
        return self._downloads_dialog

    def show_downloads(self):
        dlg = self.downloads_dialog
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()

    # ---------- перевод страниц ----------
    def _build_translate_button(self):
        btn = QToolButton()
        btn.setText("文A")
        btn.setToolTip("Перевести страницу")
        btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)

        menu = QMenu(btn)
        self.translate_action = menu.addAction("Перевести")
        self.translate_action.triggered.connect(self.translate_current)
        self.original_action = menu.addAction("Показать оригинал")
        self.original_action.triggered.connect(self.show_original)
        menu.addSeparator()

        lang_menu = menu.addMenu("Язык перевода")
        group = QActionGroup(self)
        group.setExclusive(True)
        current = self.settings.get("translate_lang", "ru")
        for code, name in LANGS:
            act = lang_menu.addAction(name)
            act.setCheckable(True)
            act.setChecked(code == current)
            group.addAction(act)
            act.triggered.connect(lambda _=False, c=code: self.set_translate_lang(c))

        menu.aboutToShow.connect(self.refresh_translate_menu)
        btn.setMenu(menu)
        self.translate_button = btn
        self.refresh_translate_menu()
        return btn

    def refresh_translate_menu(self):
        lang = self.settings.get("translate_lang", "ru")
        view = self.current_view()
        url = view.url().toString() if view else ""
        translated = original_url(url) is not None
        self.translate_action.setText("Перевести на: %s" % LANG_NAMES.get(lang, lang))
        self.translate_action.setEnabled(translate_url(original_url(url) or url, lang) is not None)
        self.original_action.setEnabled(translated)

    def set_translate_lang(self, code):
        self.settings["translate_lang"] = code
        save_settings(self.settings)
        self.refresh_translate_menu()

    def translate_current(self):
        view = self.current_view()
        url = view.url().toString()
        lang = self.settings.get("translate_lang", "ru")
        target = translate_url(original_url(url) or url, lang)
        if target is None:
            QMessageBox.information(
                self, "Перевод",
                "Эту страницу нельзя перевести. Откройте обычный сайт (http/https), "
                "а не стартовую страницу или локальный адрес.")
            return
        view.setUrl(QUrl(target))

    def show_original(self):
        view = self.current_view()
        orig = original_url(view.url().toString())
        if orig:
            view.setUrl(QUrl(orig))

    # ---------- обновления ----------
    def open_releases_page(self):
        QDesktopServices.openUrl(QUrl(RELEASES_URL))

    def make_default_browser(self):
        """Открывает настройки Windows, где surf можно выбрать браузером по умолчанию."""
        if sys.platform == "win32":
            try:
                os.startfile("ms-settings:defaultapps")
                return
            except OSError:
                pass
        QDesktopServices.openUrl(QUrl("ms-settings:defaultapps"))

    # ---------- полноэкранный режим ----------
    def _apply_fullscreen(self):
        want = self._window_fs or self._content_fs
        if want and not self.isFullScreen():
            self._was_maximized = self.isMaximized()
            self.showFullScreen()
        elif not want and self.isFullScreen():
            if self._was_maximized:
                self.showMaximized()
            else:
                self.showNormal()
        self.toolbar.setVisible(not want)
        self.title_bar.setVisible(not want)
        self.tabs.tab_bar.setVisible(not want)
        dock = getattr(self, "ai_dock", None)
        if want:
            if dock is not None and dock.isVisible():
                self._ai_was_visible = True
                dock.hide()
        elif self._ai_was_visible and dock is not None:
            self._ai_was_visible = False
            dock.show()
        self.esc_shortcut.setEnabled(self._window_fs and not self._content_fs)

    def toggle_window_fullscreen(self):
        self._window_fs = not self._window_fs
        self._apply_fullscreen()

    def exit_window_fullscreen(self):
        self._window_fs = False
        self._apply_fullscreen()

    def on_fullscreen_requested(self, request):
        # Сайт (например, видео на YouTube) просит полный экран или выход из него
        request.accept()
        self._content_fs = request.toggleOn()
        self._apply_fullscreen()

    # ---------- настройки ----------
    def open_settings(self, page="general"):
        SettingsDialog(self, page if isinstance(page, str) else "general").exec()
        self.ai_push_state()

    def set_winter(self, enabled):
        self.settings["winter"] = bool(enabled)
        save_settings(self.settings)
        js = "if (window.setWinter) { setWinter(%s); }" % ("true" if enabled else "false")
        for i in range(self.tabs.count()):
            self.tabs.widget(i).page().runJavaScript(js)
        if hasattr(self, "ai_view"):
            self.ai_call("setWinter", bool(enabled))

    # ---------- главная страница и ярлыки ----------
    def render_home(self, view):
        if view is None:
            return
        extra = self.home_extra()
        html = build_start_html(self.shortcuts, self.settings.get("winter", False),
                                self.search_engine(), extra)
        base = QUrl.fromLocalFile(str(BG_DIR) + os.sep) if extra["bg"]["type"] == "file" else QUrl()
        view.setHtml(html, base)

    def go_home(self):
        self.render_home(self.current_view())

    def handle_surf_url(self, url, view):
        try:
            view.url()  # вкладку могли уже закрыть
        except RuntimeError:
            view = self.current_view()
        q = QUrlQuery(url)

        def get(key):
            return q.queryItemValue(key, QUrl.ComponentFormattingOption.FullyDecoded)

        action = url.host()
        if view is getattr(self, "ai_view", None):
            self.handle_ai_url(url)
            return
        if action == "voice":
            self.start_voice("ai" if get("target") == "ai" else "search")
            return
        if action == "aimode":
            self.set_ai_mode(get("on") == "1")
            return
        if action == "ai":
            self.show_ai_panel()
            if get("q").strip():
                self.ai_send(get("q"))
            return
        if action == "search":
            self.surf_search(get("q"), view)
            return
        if action == "search-fill":
            self.surf_fill(get("q"), view)
            return
        if action == "home":
            self.render_home(view)
            return
        try:
            idx = int(get("i"))
        except ValueError:
            idx = -1

        if action in ("add", "edit"):
            link = normalize_url(get("url"))
            if link:
                name = get("name").strip()[:40]
                if not name:
                    name = urlparse(link).netloc.replace("www.", "")
                item = {"name": name, "url": link}
                if action == "edit" and 0 <= idx < len(self.shortcuts):
                    self.shortcuts[idx] = item
                else:
                    self.shortcuts.append(item)
                save_shortcuts(self.shortcuts)
        elif action == "delete" and 0 <= idx < len(self.shortcuts):
            self.shortcuts.pop(idx)
            save_shortcuts(self.shortcuts)

        self.render_home(view)

    # ---------- вкладки ----------
    def current_view(self):
        return self.tabs.currentWidget()

    def add_tab(self, url=None, blank=False):
        view = WebView(self)
        index = self.tabs.addTab(view, "Новая вкладка")
        self.tabs.setCurrentIndex(index)
        self.apply_page_privacy(view)

        view.urlChanged.connect(lambda qurl, v=view: self.update_url_bar(qurl, v))
        view.titleChanged.connect(lambda title, v=view: self._on_title(v, title))
        view.loadStarted.connect(lambda v=view: self._on_load_started(v))
        view.loadFinished.connect(lambda ok, v=view: self._on_load_finished(v, ok))

        if not blank:
            if url:
                view.setUrl(url if isinstance(url, QUrl) else QUrl(url))
            else:
                self.render_home(view)
                self.url_bar.clear()
                self.url_bar.setFocus()
        return view

    def close_tab(self, index):
        if self._content_fs:
            self._content_fs = False
            self._apply_fullscreen()
        if self.tabs.count() > 1:
            w = self.tabs.widget(index)
            self.tabs.removeTab(index)
            w.deleteLater()
        else:
            self.close()

    def on_tab_changed(self):
        view = self.current_view()
        if view:
            self.update_url_bar(view.url(), view)
        self.refresh_notice()

    # ---------- адресная строка ----------
    def update_url_bar(self, qurl, view):
        if view != self.current_view():
            return
        s = qurl.toString()
        self.url_bar.setText("" if self.is_home_url(qurl) else s)
        self.url_bar.setCursorPosition(0)

    def focus_url_bar(self):
        self.url_bar.setFocus()
        self.url_bar.selectAll()

    def load_url(self):
        text = self.url_bar.text().strip()
        if not text:
            return
        if self.settings.get("ai_mode", False):
            self.url_bar.clear()
            self.show_ai_panel()
            self.ai_send(text)
            return
        if text.startswith(("http://", "https://")):
            url = text
        elif " " not in text and text.startswith("localhost"):
            url = "http://" + text
        elif " " not in text and "." in text:
            url = "https://" + text
        else:
            self.run_search(text)
            return
        self.current_view().setUrl(QUrl(url))


def url_from_argument(arg):
    """Превращает аргумент командной строки (файл или адрес) в QUrl."""
    text = str(arg).strip().strip('"')
    if not text or text.startswith("-"):
        return None
    try:
        path = Path(text)
        if path.exists():
            return QUrl.fromLocalFile(str(path.resolve()))
    except OSError:
        pass
    low = text.lower()
    if re.match(r"^[a-z][a-z0-9+.-]*://", text, re.I) or low.startswith(("about:", "data:")):
        return QUrl(text)
    if low.startswith("www.") or ("." in text and " " not in text and "\\" not in text and ":" not in text):
        return QUrl("https://" + text)
    return None


def startup_urls_from_args(args):
    urls = []
    for arg in args:
        url = url_from_argument(arg)
        if url is not None and url.isValid():
            urls.append(url)
    return urls


def create_app(startup_urls=None):
    """Создаёт приложение и главное окно."""
    # Ошибки пишутся в лог, а не закрывают браузер
    sys.excepthook = log_exception
    app = QApplication(sys.argv)
    app.setApplicationName("surf")
    app.setWindowIcon(make_icon())
    app.setStyleSheet(STYLE)
    return app, Surf(startup_urls)


def main():
    """Точка входа для surf_launcher.py (запуск из .exe)."""
    app, window = create_app(startup_urls_from_args(sys.argv[1:]))
    window.show()
    return app.exec()


if __name__ == "__main__":
    app, window = create_app(startup_urls_from_args(sys.argv[1:]))
    window.show()
    sys.exit(app.exec())
