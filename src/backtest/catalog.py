"""Ölçülebilecek aday değişiklikler kataloğu. Hiçbiri karar değildir; ölçüm sonrası kullanıcı seçer.

`flag`: çekirdekte bu değişikliği açan config anahtarı (None = henüz eklenmedi; deney istendiğinde
kapalı bayrak olarak eklenir, varsayılan bugünkü davranıştır).
"""
CATALOG = [
    {"code": "E01", "title": "Kararı yalnızca kapanmış mumla vermek", "kind": "correctness", "flag": "include_forming=false"},
    {"code": "E02", "title": "OB temasını zorunlu kapı yapmak", "kind": "correctness", "flag": None},
    {"code": "E03", "title": "Displacement'a yön şartı", "kind": "correctness", "flag": None},
    {"code": "E04", "title": "FVG puanına konum şartı", "kind": "correctness", "flag": None},
    {"code": "E05", "title": "EMA10 mesafesini ATR'ye bağlamak", "kind": "correctness", "flag": None},
    {"code": "E06", "title": "RSI tavanını SMC puanlarından sonra uygulamak", "kind": "correctness", "flag": None},
    {"code": "E07", "title": "SL yöntemi (sabit / bölgeye dayalı / ATR) × lot yöntemi", "kind": "risk", "flag": None},
    {"code": "E08", "title": "TP yöntemi (2R tam / 1R / kısmi + BE / runner)", "kind": "performance", "flag": None},
    {"code": "E09", "title": "Seans penceresi", "kind": "performance", "flag": None},
    {"code": "E10", "title": "Bölge yakınlığı eşiği", "kind": "performance", "flag": None},
    {"code": "E11", "title": "Örtüşmeye dayalı bölge tekilliği", "kind": "correctness", "flag": None},
    {"code": "E12", "title": "Açık riski sayan devre kesici", "kind": "risk", "flag": None},
    {"code": "E13", "title": "Üst zaman dilimi yön filtresi", "kind": "performance", "flag": None},
    {"code": "E14", "title": "Tatil filtresi (kural tabanlı ABD tatilleri)", "kind": "risk", "flag": None},
    {"code": "E15", "title": "Kurulum tersine dönünce çıkış", "kind": "performance", "flag": None},
    {"code": "E16", "title": "5 pozisyon sınırında aynı döngüde açılanları saymak", "kind": "risk", "flag": None},
]


def get(code: str):
    return next((c for c in CATALOG if c["code"] == code), None)
