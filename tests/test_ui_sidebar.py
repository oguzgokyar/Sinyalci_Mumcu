# tests/test_ui_sidebar.py
import re
from pathlib import Path
from tests.test_ui_strategy_accordion import REQUIRED_STRATEGY_IDS, STRATEGY_ACCORDION_SECTIONS

UI_INDEX_PATH = Path("ui/index.html")


def test_ui_index_file_exists():
    assert UI_INDEX_PATH.exists(), "ui/index.html dosyası mevcut olmalıdır."


def test_sidebar_and_wallet_card_present():
    content = UI_INDEX_PATH.read_text(encoding="utf-8")
    
    # Sol Kenar Çubuğu (Sidebar) bileşenleri
    assert 'id="sidebar-watchlist"' in content, "Sidebar konteyneri (#sidebar-watchlist) bulunmalıdır."
    assert 'id="sidebar-wallet-card"' in content, "Sidebar en üstünde Kasa Kartı (#sidebar-wallet-card) bulunmalıdır."
    assert 'id="sidebar-symbol-cards"' in content, "Etkin parite kartları konteyneri (#sidebar-symbol-cards) bulunmalıdır."
    assert 'id="sidebar-active-count"' in content, "Aktif parite sayısı rozeti (#sidebar-active-count) bulunmalıdır."
    
    # Kasa kartı detay alanları
    assert 'id="sb-balance"' in content, "Kasa kartı bakiye alanı (#sb-balance) bulunmalıdır."
    assert 'id="sb-daily-pnl"' in content, "Kasa kartı günlük net kâr/zarar alanı (#sb-daily-pnl) bulunmalıdır."
    assert 'id="sb-floating-pnl"' in content, "Kasa kartı yüzen PnL alanı (#sb-floating-pnl) bulunmalıdır."


def test_radar_removed_from_operations_and_moved_to_cockpit():
    content = UI_INDEX_PATH.read_text(encoding="utf-8")
    
    # tab-operations bloğunu izole et
    op_match = re.search(r'<div\s+id="tab-operations"[^>]*>(.*?)<div\s+id="tab-strategy"', content, re.DOTALL)
    assert op_match is not None, "tab-operations bölümü bulunmalıdır."
    op_content = op_match.group(1)
    
    # Fırsat Radarı kartları işlemler & sinyaller sayfasından kaldırılmış olmalıdır
    assert 'id="op-radar-grid"' not in op_content, (
        "op-radar-grid tab-operations içinden kaldırılmış olmalıdır."
    )
    assert "⚡ Fırsat Radarı & Canlı Teknik Puanlama" not in op_content, (
        "Fırsat Radarı başlığı tab-operations içinden kaldırılmış olmalıdır."
    )
    
    # tab-cockpit bloğunu izole et
    cockpit_match = re.search(r'<div\s+id="tab-cockpit"[^>]*>(.*?)<div\s+id="tab-operations"', content, re.DOTALL)
    assert cockpit_match is not None, "tab-cockpit bölümü bulunmalıdır."
    cockpit_content = cockpit_match.group(1)
    
    # Parite analiz & fırsat radarı kartı kokpitte yer almalıdır
    assert 'id="cockpit-radar-card"' in cockpit_content, (
        "cockpit-radar-card canlı kokpit içerisinde yer almalıdır."
    )


def test_cockpit_three_column_grid_elements():
    content = UI_INDEX_PATH.read_text(encoding="utf-8")
    
    cockpit_match = re.search(r'<div\s+id="tab-cockpit"[^>]*>(.*?)<div\s+id="tab-operations"', content, re.DOTALL)
    assert cockpit_match is not None, "tab-cockpit bölümü bulunmalıdır."
    cockpit_content = cockpit_match.group(1)
    
    # Grafiğin altındaki 3 bölüm (Grid kartları)
    assert 'id="cockpit-radar-card"' in cockpit_content, "1. Bölüm: Parite Analiz & Radar kartı mevcut olmalıdır."
    assert 'id="cockpit-poi-card"' in cockpit_content, "2. Bölüm: Aktif POI & FVG kartı mevcut olmalıdır."
    assert 'id="cockpit-logs-card"' in cockpit_content, "3. Bölüm: Canlı Olay Logları kartı mevcut olmalıdır."
    
    # POI ve Log elementlerinin ID'leri korunmalıdır
    assert 'id="poi-list"' in cockpit_content, "#poi-list kokpit 3'lü grid içinde bulunmalıdır."
    assert 'id="poi-count"' in cockpit_content, "#poi-count kokpit 3'lü grid içinde bulunmalıdır."
    assert 'id="event-logs"' in cockpit_content, "#event-logs kokpit 3'lü grid içinde bulunmalıdır."


def test_sidebar_and_radar_javascript_bindings():
    content = UI_INDEX_PATH.read_text(encoding="utf-8")
    
    assert "function renderSidebarWatchlist" in content, "renderSidebarWatchlist fonksiyonu tanımlı olmalıdır."
    assert "function updateSidebarActiveState" in content, "updateSidebarActiveState fonksiyonu tanımlı olmalıdır."
    assert "function updateSidebarWalletCard" in content, "updateSidebarWalletCard fonksiyonu tanımlı olmalıdır."
    assert "function renderCockpitRadarAnalysis" in content, "renderCockpitRadarAnalysis fonksiyonu tanımlı olmalıdır."
    assert "function goToCockpitSymbol" in content, "goToCockpitSymbol fonksiyonu tanımlı olmalıdır."


def test_sidebar_preserves_existing_strategy_ids():
    content = UI_INDEX_PATH.read_text(encoding="utf-8")
    for elem_id in REQUIRED_STRATEGY_IDS:
        assert f'id="{elem_id}"' in content, f"Gerekli ID {elem_id} kesinlikle korunmalıdır."
    for sec in STRATEGY_ACCORDION_SECTIONS:
        assert f'id="{sec}-body"' in content, f"Accordion body {sec}-body kesinlikle korunmalıdır."


def test_header_symbol_buttons_removed():
    content = UI_INDEX_PATH.read_text(encoding="utf-8")
    assert 'id="header-symbol-selector"' not in content, (
        "Eski header-symbol-selector butonu kaldırılmış olmalıdır."
    )


def test_sidebar_positioned_on_right_and_card_layout():
    content = UI_INDEX_PATH.read_text(encoding="utf-8")
    
    # Sidebar masaüstünde sağda (md:order-last), mobilde üstte (order-first) olmalıdır
    pattern = r'id="sidebar-watchlist"[^>]*class="[^"]*\bmd:order-last\b[^"]*"'
    assert re.search(pattern, content) is not None, (
        "sidebar-watchlist masaüstünde sağ sütuna (md:order-last) yerleştirilmelidir."
    )
    
    # Parite kartı şablonunda: hisse adı büyük (text-sm font-black text-white), fiyat ve rozet yer almalıdır
    assert "font-black text-sm text-white" in content, (
        "Parite kartlarında sembol adı büyük ve belirgin (text-sm font-black text-white) olmalıdır."
    )
    assert 'id="sb-price-${sym}"' in content, "Parite kartlarında fiyat alanı bulunmalıdır."
    assert 'id="sb-badge-${sym}"' in content, "Parite kartlarında yön rozeti bulunmalıdır."
    assert 'id="sb-score-${sym}"' in content, "Parite kartlarında skor alanı bulunmalıdır."


def test_position_cards_cleaned_header():
    content = UI_INDEX_PATH.read_text(encoding="utf-8")
    assert "M15 ↗" not in content, "İşlem kartlarındaki 'M15 ↗' rozeti kaldırılmış olmalıdır."
    assert 'class="text-[11px] font-mono text-gray-400 hidden sm:inline">${uid}</span>' not in content, (
        "İşlem kartları üst barındaki UID etiketi kaldırılmış olmalıdır."
    )


def test_logo_swing_algo_badge_removed():
    content = UI_INDEX_PATH.read_text(encoding="utf-8")
    assert "12-72h Swing Algo</span>" not in content, (
        "Logo bölümündeki '12-72h Swing Algo' rozeti kaldırılmış olmalıdır."
    )


def test_cockpit_defaults_to_first_active_watchlist_symbol():
    content = UI_INDEX_PATH.read_text(encoding="utf-8")

    assert "async function startApp()" in content, (
        "Başlangıç akışı için async startApp() fonksiyonu tanımlı olmalıdır."
    )
    start_match = re.search(
        r"async function startApp\(\)\s*\{(.*?)\n\s*\}\s*\n\s*startApp\(\);",
        content,
        re.DOTALL,
    )
    assert start_match is not None, "startApp() tanımlanmalı ve hemen çağrılmalıdır."
    boot_block = start_match.group(1)

    assert "await loadWatchlistCheckboxes();" in boot_block, (
        "Başlangıçta etkin pariteler listesi beklenmelidir (await loadWatchlistCheckboxes())."
    )
    assert "currentSymbol = currentWatchlist[0];" in boot_block, (
        "İlk ziyarette currentSymbol varsayılan olarak currentWatchlist[0] olmalıdır."
    )
    assert boot_block.index("currentSymbol = currentWatchlist[0];") < boot_block.index("initChart();"), (
        "initChart() çağrısından önce currentSymbol ilk etkin pariteye ayarlanmalıdır."
    )
    assert boot_block.index("currentSymbol = currentWatchlist[0];") < boot_block.index("fetchLiveMarketData(true);"), (
        "fetchLiveMarketData(true) çağrısından önce currentSymbol ilk etkin pariteye ayarlanmalıdır."
    )


def test_cockpit_and_operations_positions_full_height_without_footer_or_scroll():
    content = UI_INDEX_PATH.read_text(encoding="utf-8")

    # 1. Kokpit 'Algoritmik Pozisyon & Kurulum' altında ekstra alt bilgi alanı olmamalı
    assert "Otopilot SL/TP1 infaz takibi aktif" not in content, (
        "Algoritmik Pozisyon & Kurulum altında alt bilgi alanı bulunmamalıdır."
    )
    assert "Altın: 100oz • FX: 100k" not in content, (
        "Algoritmik Pozisyon & Kurulum altında sözleşme boyutu alt alanı bulunmamalıdır."
    )

    # 2. İşlemler & Sinyaller 'Açık Sanal İşlemler' scroll kısıtı olmadan tam yükseklik olmalı
    op_pos_match = re.search(
        r'<div\s+id="op-positions-container"\s+class="([^"]*)"',
        content,
    )
    assert op_pos_match is not None, "#op-positions-container elementi bulunmalıdır."
    op_pos_classes = op_pos_match.group(1)
    assert "overflow-y-auto" not in op_pos_classes, (
        "#op-positions-container üzerinde dikey scroll (overflow-y-auto) olmamalıdır."
    )
    assert "max-h-" not in op_pos_classes, (
        "#op-positions-container üzerinde sabit max-h kısıtı olmamalıdır."
    )


def test_cockpit_layout_positions_only_right_and_chain_card_beside_radar():
    content = UI_INDEX_PATH.read_text(encoding="utf-8")

    cockpit_match = re.search(
        r'<div\s+id="tab-cockpit"[^>]*>(.*?)<div\s+id="tab-operations"',
        content,
        re.DOTALL,
    )
    assert cockpit_match is not None
    cockpit = cockpit_match.group(1)

    # Sağ pozisyon paneli en sonda (altında başka kart yok)
    pos_idx = cockpit.index('id="cockpit-positions-panel"')
    assert pos_idx > cockpit.index('id="cockpit-radar-card"')
    assert pos_idx > cockpit.index('id="cockpit-chain-card"')
    assert pos_idx > cockpit.index('id="cockpit-poi-card"')
    assert pos_idx > cockpit.index('id="cockpit-logs-card"')

    # Radar ve Karar Zinciri aynı satırda, POI onların altında
    assert cockpit.index('id="cockpit-radar-card"') < cockpit.index('id="cockpit-chain-card"')
    assert cockpit.index('id="cockpit-chain-card"') < cockpit.index('id="cockpit-poi-card"')

    # Karar Zinciri Kartı bölüm puanı alanları ve JS render fonksiyonu
    for elem_id in (
        "ck-chain-symbol",
        "ck-chain-total-score",
        "ck-chain-trend",
        "ck-chain-pullback",
        "ck-chain-rsi",
        "ck-chain-ob",
        "ck-chain-fvg",
        "ck-chain-disp",
    ):
        assert f'id="{elem_id}"' in cockpit, f"{elem_id} Karar Zinciri kartında bulunmalıdır."

    assert "function renderCockpitChainCard" in content
    assert "Sweep+CHoCH Algo Platformu" in content
    assert "Sweep+CHoCH" in content
    assert "Sweep+CHoCH • 1:2R" not in content  # TP artık yapılandırılabilir
    assert "YAPISAL SL" in content


def test_sidebar_live_prices_not_wiped_by_positions_tick_and_polling_cut():
    content = UI_INDEX_PATH.read_text(encoding="utf-8")

    # Canlı fiyat önbelleği ve WS güncellemesi
    assert "let livePrices = {};" in content
    assert "function updateSidebarPositionBadges" in content
    assert "function updateSidebarRadarCells" in content

    # renderPositionsData artık tüm sidebar DOM'unu yıkıp renderSidebarWatchlist çağırmamalı
    pos_fn = re.search(r"function renderPositionsData\(positions\)\s*\{(.*?)\n\s{4}\}", content, re.DOTALL)
    assert pos_fn is not None
    assert "renderSidebarWatchlist()" not in pos_fn.group(1), (
        "renderPositionsData her positions_tick'te renderSidebarWatchlist() ile canlı fiyatları sıfırlamamalıdır."
    )
    assert "updateSidebarPositionBadges()" in pos_fn.group(1)

    # WS market_tick hem livePrices'a yazar hem aktif grafiğin mumunu canlı günceller; radar_tick dinlenir
    assert "livePrices[symKey]" in content
    assert "candleSeries.update" in content
    assert "msg.event === 'radar_tick'" in content

    # Gereksiz agresif HTTP polling kaldırılmış/seyreltilmiş olmalı
    assert "setInterval(fetchPositions, 5000)" not in content
    assert "setInterval(loadRadarCards, 15000)" not in content

