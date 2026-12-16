"""Preserve all scanner findings while preventing matched secret values in CI artifacts."""
import json,pathlib,sys

def sanitize(report):
    if not isinstance(report,dict) or not isinstance(report.get("Results"),list):
        raise ValueError("Scanner result structure required")
    total=0
    for result in report["Results"]:
        if not isinstance(result,dict):raise ValueError("Invalid scanner result")
        if "Secrets" not in result or result["Secrets"] is None:continue
        if not isinstance(result["Secrets"],list):raise ValueError("Invalid secret findings")
        clean=[]
        for finding in result["Secrets"]:
            if not isinstance(finding,dict):raise ValueError("Invalid secret finding")
            # Preserve identity, severity, location and the count. Never export
            # Match, Code, surrounding source lines or other free-form fields.
            row={}
            for key in ("RuleID","Severity","Category","StartLine","EndLine"):
                value=finding.get(key)
                if isinstance(value,(str,int)) and not isinstance(value,bool):
                    row[key]=value
            row["MatchedContentRedacted"]=True
            clean.append(row);total+=1
        result["Secrets"]=clean
    return report,total

def main():
    source,target=map(pathlib.Path,sys.argv[1:3])
    if source.resolve()==target.resolve():raise ValueError("Separate evidence file required")
    report,total=sanitize(json.loads(source.read_text()))
    target.write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps({"secret_finding_count_preserved":total,"raw_match_content_exported":False}))
if __name__=="__main__":main()
