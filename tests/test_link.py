"""The parts of the linking that need no network: reading archive records and choosing evidence."""
from met_arch_discovery.archives import record, years
from met_arch_discovery.link import Index, classify, locus_keys, rulers_in
from met_arch_discovery.met import ex_years, people_in


def obj(i, **k):
    o = {"id": i, "dept": 10, "accession": "", "title": "", "name": "", "medium": "", "culture": "", "period": "",
         "dynasty": "", "reign": "", "region": "", "site": "", "locus": "", "excavation": "", "credit": "", "date": "",
         "image": "", "url": "", "tags": []}
    o.update(k)
    o["people"] = list(dict.fromkeys(people_in(o["excavation"]) + people_in(o["credit"])))
    o["ex_years"] = ex_years(o["excavation"])
    return o


OBJS = [obj(1, accession="10.177.2", title="Composite Papyrus Capital", site="Hibis", locus="Entrance kiosk", excavation="MMA excavations, 1909–10"),
        obj(2, accession="30.8.56", title="Shabti of Yuya", site="Valley of the Kings", excavation="Davis/Quibell & Weigall excavations, 1905"),
        obj(3, accession="20.3.1", title="Model boat", site="Deir el-Bahri", locus="Tomb of Meketre (TT 280)", excavation="MMA excavations, 1919–20"),
        obj(4, accession="74.51.1", title="Head", dept=13, credit="The Cesnola Collection, Purchased by subscription, 1874–76")]


def test_people_and_years():
    assert people_in("Carnarvon/Carter excavations, 1911") == ["Carnarvon", "Carter"]
    assert "Davis" in people_in("Gift of Theodore M. Davis, 1909")
    assert people_in("Gift of the Egypt Exploration Society, 1909") == []
    assert ex_years("MMA excavations, 1909–10") == [1909, 1910]
    assert years("1907; 1908") == [1907, 1908]


def test_locus_and_rulers():
    assert {"TT280", "of meketre"} <= locus_keys("Tomb of Meketre (TT 280)")
    assert "of ramesses IV" in {k for k in locus_keys("Notes on the Tomb of Ramesses IV")} or "of ramesses iv" in locus_keys("Notes on the Tomb of Ramesses IV")
    assert rulers_in("Joint reign of Hatshepsut and Thutmose III") == ["Hatshepsut", "Thutmose III"]


def test_evidence():
    ix = Index(OBJS, None)
    r = record("kharga", "p16028coll10", "1", {"title": ["Hibis: entrance kiosk, papyrus capital"], "date": ["1909; 1910"]})
    c = ix.candidates(ix.features(r))
    assert c[0] == ["season", "site"] and classify(c[0]) == "context"
    r = record("x", "a", "2", {"title": ["Deir el-Bahri, Tomb of Meketre, models as found"], "date": ["1920"]})
    c = ix.candidates(ix.features(r))
    assert classify(c[2]) == "strong"
    r = record("x", "a", "3", {"title": ["List of objects incl. 30.8.56"]})
    c = ix.candidates(ix.features(r))
    assert classify(c[1]) == "exact"


def test_group_is_context():
    assert classify(["person", "season", "site"], group=600) == "context"
    assert classify(["person", "season", "site"], group=3) == "strong"
    assert classify(["text"]) == "suggested"
    assert classify(["cited", "site"]) == "context"


def test_reading_rules():
    assert years("1904-10-28") == [1904]
    ix = Index(OBJS, None)
    f = ix.features(record("weigall", "a", "4", {"title": ["Letter from Weigall in Hibis to his mother [1910]"]}))
    assert f["sites"] == []  # where the letter was written is not its subject
    f = ix.features(record("x", "a", "5", {"title": ["Photographs by W. J. Palmer-Davis and notes by T. M. Davis"]}))
    assert f["persons"] == ["Davis"]
    f = ix.features(record("x", "a", "6", {"title": ["Note on the house of Davis"]}))
    assert f["persons"] == []  # a bare surname in running text is not enough
    f = ix.features(record("x", "a", "7", {"title": ["Valley of the Kings, notes"], "relation": ["Reeves, The Tomb of Yuya and Tjuyu, 2013"]}))
    assert "of yuya" in f["ref_loci"] and "of yuya" not in f["loci"]
