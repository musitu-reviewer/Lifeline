"""Explicit, narrow Phase 1 residual-risk disposition. Never a release decision."""
import re
VERSION='1:4.17.4-2ubuntu3.2'
CVE='CVE-2026-150246'
PACKAGES={'login.defs','passwd'}
HASHES={'login.defs':'c30acd71f93b9d48b32cbbfc19838639e06fc375ecddc63a9cac92010576d031','passwd':'ad891409b350fd1948436d4fb8d81fc01c639e49105bce1cc4a6a5dd39e0f392'}
OWNER='0beb60764395b771c114939cc5fd9d8561a0729a9750c9c48d4e68f86a1bc1db'

def evaluate(t,s,g,inventory,proof,image):
    result={'classification':'SCOPED_PHASE1_RESIDUAL_RISK_NOT_RELEASE','owner_checkpoint':OWNER,'image_id':image,'accepted':False,'release_authorized':False,'records':{'trivy':[],'grype':[]}}
    def reject(reason):
        result['reason']=reason;return result
    if not isinstance(image,str) or not re.fullmatch(r'sha256:[a-f0-9]{64}',image): return reject('Invalid image identity')
    os=t.get('Metadata',{}).get('OS',{})
    if os.get('Family')!='ubuntu' or str(os.get('Name'))!='26.04':return reject('Unexpected Trivy OS')
    if s.get('distro',{}).get('id')!='ubuntu' or str(s.get('distro',{}).get('versionID'))!='26.04':return reject('Unexpected Syft OS')
    if not isinstance(t.get('Results'),list) or not t['Results'] or not isinstance(g.get('matches'),list) or not s.get('artifacts'):return reject('Missing raw scanner evidence')
    if g.get('ignoredMatches') or any(r.get('ModifiedFindings') for r in t['Results']):return reject('Suppression not permitted')
    for r in t['Results']:
        for v in r.get('Vulnerabilities') or []:
            sev=v.get('Severity','').upper()
            if sev in ('CRITICAL','HIGH'):
                result['records']['trivy'].append({'package':v.get('PkgName'),'version':v.get('InstalledVersion'),'id':v.get('VulnerabilityID'),'severity':sev,'ubuntu_deb':r.get('Class')=='os-pkgs' and r.get('Type')=='ubuntu' and v.get('DataSource',{}).get('ID')=='ubuntu'})
    for m in g['matches']:
        v,a=m['vulnerability'],m['artifact'];sev=v.get('severity','').upper()
        if sev in ('CRITICAL','HIGH'):
            result['records']['grype'].append({'package':a.get('name'),'version':a.get('version'),'id':v.get('id'),'severity':sev,'ubuntu_deb':a.get('type')=='deb' and v.get('namespace')=='ubuntu:distro:ubuntu:26.04' and {'name':'shadow'} in a.get('upstreams',[])})
    if not any(result['records'].values()):result.update(accepted=True,reason='ZERO_SEVERE');return result
    for rows in result['records'].values():
        names=[r['package'] for r in rows]
        if len(rows)>2 or len(set(names))!=len(rows) or any(r['package'] not in PACKAGES or r['version']!=VERSION or r['id']!=CVE or r['severity']!='HIGH' or not r['ubuntu_deb'] for r in rows):return reject('Unapproved, duplicate or critical finding')
    trivy_names={r['package'] for r in result['records']['trivy']}
    grype_names={r['package'] for r in result['records']['grype']}
    # The owner approved named findings per scanner, not a requirement that a
    # scanner continue reporting them after its metadata is corrected.
    # Admit only the observed improvement (Trivy zero, Grype exact named pair);
    # keep all other disagreement fail-closed and still require both package
    # inventories and exact signed publisher integrity below.
    observed_metadata_difference=not trivy_names and grype_names==PACKAGES
    if trivy_names!=grype_names and not observed_metadata_difference:return reject('Scanner disposition differs')
    native=[r.split('\t') for r in inventory.splitlines()]
    for name in PACKAGES:
        if [r for r in native if r[0].split(':')[0]==name]!=[[name,VERSION,'installed']]:return reject('Installed package identity differs')
        tp=[p for r in t['Results'] if r.get('Class')=='os-pkgs' and r.get('Type')=='ubuntu' for p in r.get('Packages') or [] if p.get('Name')==name]
        sp=[p for p in s['artifacts'] if p.get('type')=='deb' and p.get('name')==name]
        if len(tp)!=1 or (tp[0].get('Version'),tp[0].get('Release'),tp[0].get('Epoch'),tp[0].get('SrcName'))!=('4.17.4','2ubuntu3.2',1,'shadow'):return reject('Trivy source identity differs')
        if len(sp)!=1 or sp[0].get('version')!=VERSION or sp[0].get('metadata',{}).get('source')!='shadow':return reject('Syft source identity differs')
    if not isinstance(proof,dict) or proof.get('classification')!='SCOPED_EXACT_IMAGE_SHADOW_PACKAGE_INTEGRITY_NOT_RELEASE' or proof.get('image_id')!=image or proof.get('publisher_notice')!='USN-9867-1' or proof.get('version')!=VERSION or proof.get('signed_package_sha256')!=HASHES or proof.get('installed_control_metadata_match') is not True or type(proof.get('dpkg_verify_exit')) is not int or proof['dpkg_verify_exit']!=0 or proof.get('dpkg_verify_output')!='' or proof.get('release_authorized') is not False:return reject('Exact image authenticated package integrity evidence required')
    if observed_metadata_difference:result['scanner_disposition']='TRIVY_ZERO_GRYPE_NAMED_PAIR'
    result.update(accepted=True,reason='OWNER_ACCEPTED_NAMED_RESIDUALS')
    return result
