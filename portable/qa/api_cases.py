"""Check the real service through loopback from outside the clean root."""
import argparse
import json
from pathlib import Path
from urllib.request import build_opener, ProxyHandler, Request

FLAGS = "FEVER SPLENOMEGALY CNS_INVOLVEMENT HEMORRHAGE ARTHRITIS HEMOPHAGOCYTOSIS NK_LOW SJIA_KNOWN_OR_SUSPECTED LAB_NOT_OTHERWISE_EXPLAINED".split()
EXPECTED = {"yes": ["MET", "MET", "MET"], "no": ["NOT_APPLICABLE", "MET", "NOT_APPLICABLE"],
            "unknown": ["INDETERMINATE", "MET", "INDETERMINATE"]}
def make_request(doc, mode):
    review, evidence, flags = [], {}, {}
    for row, page in zip(doc["rows"], doc["pages"]):
        key = row["key"]
        review.append(dict(key=key, included=True, fields=row["fields"], exam_date=""))
        sources = {}
        for i, block in enumerate(page["blocks"]):
            text = block["text"]
            field = {"SYNTHETIC/1": "catalog", "SYN-CD25-CAL/1": "calibration",
                     "arbitrary unit concentration": "measure_property"}.get(text)
            value = text
            for prefix, k in (("Specimen: ", "specimen"), ("Method: ", "method")):
                if text.startswith(prefix):
                    field, value = k, text[len(prefix):]
            if field:
                sources[field] = {"block": str(i), "text": value}
            code, _, polarity = text.partition(" : ")
            if code in FLAGS:
                assert polarity == mode.upper() and mode in ("yes", "no")
                flags[code] = dict(page=page["number"], block=i, text=text, box=block["box"],
                                   sha256=doc["sha256"], verified=True, value=mode=="yes")
        evidence[key] = sources
    report = dict(nature="SYNTHETIC", research_enzymes=True, document=doc,
                  review=dict(rows=review, texts={}), verified=list(evidence), evidence=evidence)
    return report, flags

def verify(base, root):
    client = build_opener(ProxyHandler({}))
    def api(path, body=None):
        request = Request(base + "/api/ptds/v1" + path,
                          data=None if body is None else json.dumps(body).encode(),
                          headers={"Content-Type":"application/json"})
        with client.open(request, timeout=30) as response:
            return json.load(response)
    health=api("/health")
    assert health["version"]=="1.0.3-sjia-portable" and health["h5_entry_present"]
    batch = api("/batches", {"title":"portable smoke", "synthetic":True,
                             "rows":[{"name":"Ferritin","value":"25","unit":"ng/mL"}]})
    assert api("/batches/"+batch["id"])["rows"][0]["raw"]["value"]=="25"
    for mode, expected in EXPECTED.items():
        doc=json.loads((root/"examples"/f"sjia-{mode}.json").read_bytes())
        report, flags=make_request(doc,mode)
        assert len(flags)==(0 if mode=="unknown" else 9)
        preview=api("/report-preview", report)
        assert preview["adoptable"] is False and preview["professional_review"]=="PENDING"
        assert {v["item"]:v["conversion"]["display"] for v in preview["research_observations"]}=={"AST":"60","LDH":"700"}
        assert len(preview["preview"]["rows"])==10
        packet=api("/report-rules",dict(report=report,flag_reviews=flags))
        assert packet["state"]=="DONE" and packet["conflicts"]=={}
        assert [r["rule"] for r in packet["rules"]]==["R1","R2","R3"]
        assert [r["result"] for r in packet["rules"]]==expected
        state={"yes":True,"no":False,"unknown":None}[mode]
        assert packet["flag_status"]==dict.fromkeys(FLAGS,state)
        print(mode,expected,flush=True)

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("base")
    parser.add_argument("root",type=Path)
    args=parser.parse_args()
    verify(args.base,args.root)
