"""Markdown raporları (vault'a yazılır)."""
from datetime import datetime, timezone
from typing import Any, Dict, Optional


def _fmt(x, nd=3):
    return "—" if x is None else (f"{x:+.{nd}f}" if isinstance(x, float) else str(x))


def run_report(title: str, spec: Dict[str, Any], summary: Dict[str, Any], run_id: int) -> str:
    n, g = summary["net"], summary["gross"]
    vr = summary.get("vs_random", {})
    lines = [
        "---", f"title: {title}", f"created: {datetime.now(timezone.utc).date().isoformat()}", "type: backtest",
        "tags: [backtest, rapor]", "---", "", f"# {title}", "",
        f"- kosu_id:: {run_id}",
        f"- donem:: {spec['start']} → {spec['end']} · semboller: {', '.join(spec['symbols'])}",
        f"- mod:: {'hızlı (H1 kapanışı)' if spec['cadence_min'] == 0 else str(spec['cadence_min']) + ' dk karar sıklığı'}"
        f"{'' if spec.get('include_forming', True) else ' · yalnızca kapanmış mum'}",
        f"- haber_filtresi:: {'yok (geçmiş takvim yok)' if summary.get('news_filter') in (None, 'none') else summary['news_filter']}",
        "", "## Özet", "",
        "| Ölçü | Net (maliyetli) | Brüt (mid) |", "|---|---|---|",
        f"| İşlem | {n['n']} | {g['n']} |",
        f"| Kazanma oranı | %{n['win_rate']} | %{g['win_rate']} |",
        f"| Beklenti (R/işlem) | {_fmt(n['expectancy_r'])} [{_fmt(n.get('ci_lo'))}; {_fmt(n.get('ci_hi'))}] | {_fmt(g['expectancy_r'])} |",
        f"| Toplam R | {_fmt(n['total_r'], 1)} | {_fmt(g['total_r'], 1)} |",
        f"| Profit factor | {n['profit_factor']} | {g['profit_factor']} |",
        f"| En büyük düşüş (R) | {n['max_dd_r']} | {g['max_dd_r']} |",
        f"| PnL ($, sabit lot) | {n['pnl_usd']} | — |", "",
        "## Rastgele yön tabanı", "",
        f"Net (taban da aynı maliyeti öder): rastgele yön beklentisi {_fmt(vr.get('random_expectancy'))}R; "
        f"fark {_fmt(vr.get('delta'))}R [{_fmt(vr.get('ci_lo'))}; {_fmt(vr.get('ci_hi'))}] (takvim günü bloklu bootstrap).",
        f"Brüt (maliyetsiz): fark {_fmt(summary.get('vs_random_gross', {}).get('delta'))}R "
        f"[{_fmt(summary.get('vs_random_gross', {}).get('ci_lo'))}; {_fmt(summary.get('vs_random_gross', {}).get('ci_hi'))}].", "",
        "## Maliyet duyarlılığı (net beklenti, R)", "",
        " · ".join(f"×{k}: {_fmt(v)}" for k, v in summary.get("cost_sensitivity", {}).items()), "",
        "## Sembol kırılımı (net)", "", "| Sembol | n | Kazanma | Beklenti | Toplam R |", "|---|---|---|---|---|",
    ]
    for s, m in n.get("by_symbol", {}).items():
        lines.append(f"| {s} | {m['n']} | %{m['win_rate']} | {_fmt(m['expectancy_r'])} | {_fmt(m['total_r'], 1)} |")
    lines += ["", "## Yıl kırılımı (net)", "", "| Yıl | n | Beklenti | Toplam R |", "|---|---|---|---|"]
    for y, m in n.get("by_year", {}).items():
        lines.append(f"| {y} | {m['n']} | {_fmt(m['expectancy_r'])} | {_fmt(m['total_r'], 1)} |")
    lines += ["", "## Engelleme nedenleri", "",
              " · ".join(f"{k}: {v}" for k, v in sorted(summary.get("blocked_counts", {}).items())) or "—", "",
              f"Simülatör kontrolü (aynı yön yeniden oynatma ile yön uyumu): {summary.get('sim_check', {}).get('sim_agreement')}",
              f"Döngü sayısı: {summary.get('cycles')} · üretilen sinyal: {summary.get('signals')}"]
    return "\n".join(lines) + "\n"


def compare_report(code: str, title: str, cmp: Dict[str, Any], run_a: int, run_b: int,
                   trials: Optional[int] = None, trials_total: Optional[int] = None) -> str:
    d, v = cmp["delta"], cmp["verdict"]
    lines = ["---", f"title: {code} — {title}", f"created: {datetime.now(timezone.utc).date().isoformat()}",
             "type: backtest_ab", "tags: [backtest, ab]", "---", "", f"# {code} — {title}", "",
             f"- oneri:: **{v['verdict']}**", f"- tur:: {cmp['kind']}", f"- kosular:: A={run_a} · B={run_b}",
             f"- deneme_sayisi:: {trials}",
             f"- toplam_karsilastirma:: {trials_total if trials_total is not None else '—'} (bu deney dahil; çok sayıda "
             f"karşılaştırmada tek bir %95 GA tesadüfen sıfırı geçebilir — tek başına kanıt sayılmaz)", "", "## Sonuç", "",
             f"Δ beklenti (B − A): {_fmt(d['delta'])}R, %95 GA [{_fmt(d['ci_lo'])}; {_fmt(d['ci_hi'])}] "
             f"· işlem A {d['n_a']}, B {d['n_b']} · gün {d['days']} · günlük toplam R farkı {d['daily_total_delta_r']:+.4f}",
             f"En büyük düşüş: A {cmp['max_dd_a']}R → B {cmp['max_dd_b']}R", "",
             "Gerekçe: " + "; ".join(v["reasons"]), "", "## Walk-forward (6 ay)", "",
             "| Dönem | n A | n B | Δ R |", "|---|---|---|---|"]
    for w in cmp["walkforward"]:
        lines.append(f"| {w['from']} → {w['to']} | {w['n_a']} | {w['n_b']} | {w['delta']:+.4f} |")
    frac = cmp.get("wf_positive_frac")
    lines += ["", f"Δ > 0 olan pencere oranı: {'—' if frac is None else f'%{100 * frac:.0f}'} (eşik %60)"]
    return "\n".join(lines) + "\n"
