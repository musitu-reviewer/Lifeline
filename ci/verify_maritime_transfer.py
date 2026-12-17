"""Read-only internal transfer byte verification; never release authorization.
Trusted report and manifest must come from independently authenticated CI evidence.
"""
import hashlib,json,pathlib,re,sys,zipfile

NAMES=('runtime-image.tar.gz','tari-image.tar.gz','NOTICE.txt','accepted-evidence-SHA256SUMS','runtime-package-rehearsal.json')

def require(ok,message):
    if not ok:raise ValueError(message)

def sha(data):return hashlib.sha256(data).hexdigest()

def verify_transport(path,trusted_report,trusted_manifest):
    report=json.loads(trusted_report)
    require(report.get('classification')=='SCOPED_EXACT_RUNTIME_ARCHIVE_REIMPORT_NOT_RELEASE' and report.get('release_authorized') is False and report.get('distribution_rights')=='REVIEW_REQUIRED','Unexpected trusted report scope')
    require(report.get('archive_integrity')==report.get('same_daemon_reimport')=='PASS' and report.get('original_image_registration_absent_before_load') is True,'Trusted archive rehearsal incomplete')
    require(all(report.get(k)=='PASS' for k in ('model_payload_readback','model_offline_inference','fresh_synthetic_native_installation','reimport_database_restore','reimport_attachment_restore','reimport_financial_print','reimport_banking','reimport_scheduler_lifecycle','reimport_browser','reimport_flow_daemon','reimport_tari_gateway','offline_nonroot_smoke')) and type(report.get('reimport_financial_requests')) is int and report['reimport_financial_requests']==400,'Trusted runtime qualification incomplete')
    app,model=report['image_id'],report['model_image_id']
    require(all(isinstance(i,str) and re.fullmatch(r'sha256:[0-9a-f]{64}',i) for i in (app,model)) and app!=model,'Invalid image identities')
    require(sha(trusted_manifest)==report['accepted_evidence_manifest_sha256'],'Trusted manifest does not match report')
    expected={NAMES[0]:(report['archive_sha256'],report['archive_bytes']),NAMES[1]:(report['model_archive_sha256'],report['model_archive_bytes'])}
    require(all(isinstance(h,str) and re.fullmatch(r'[0-9a-f]{64}',h) and type(n) is int and n>0 for h,n in expected.values()),'Invalid trusted archive declarations')
    path=pathlib.Path(path)
    require(path.is_file() and not path.is_symlink(),'Invalid candidate file')
    with zipfile.ZipFile(path) as z:
        infos=z.infolist()
        require(len(infos)==len(NAMES)+1 and {i.filename for i in infos}==set(NAMES+('candidate-manifest.json',)) and all(not i.is_dir() and not i.flag_bits&1 for i in infos),'Unexpected ZIP members')
        require(z.getinfo('candidate-manifest.json').file_size<=65536,'Candidate manifest too large')
        manifest=json.loads(z.read('candidate-manifest.json'))
        require(manifest.get('classification')=='INTERNAL_CANDIDATE_NOT_FOR_DISTRIBUTION' and manifest.get('release_authorized') is False and manifest.get('redistribution_authorized') is False and manifest.get('app_image_id')==app and manifest.get('model_image_id')==model,'Unexpected candidate scope or identity')
        for name,raw,message in ((NAMES[4],trusted_report,'Trusted report differs'),(NAMES[3],trusted_manifest,'Trusted manifest differs')):
            require(z.getinfo(name).file_size==len(raw) and z.read(name)==raw,message)
        for name,(digest,size) in expected.items():
            require(z.getinfo(name).file_size==size,'Archive differs: '+name)
        require(0<z.getinfo('NOTICE.txt').file_size<=16*1024*1024,'Invalid notice size')
        records={}
        for name in NAMES:
            with z.open(name) as f:
                h=hashlib.file_digest(f,'sha256').hexdigest()
            size=z.getinfo(name).file_size
            if name in expected:require((h,size)==expected[name],'Archive differs: '+name)
            records[name]={'sha256':h,'bytes':size}
        require(manifest.get('files')==records,'Candidate member manifest differs')
    return {'classification':'SCOPED_MARITIME_TRANSFER_BYTE_CHECK_NOT_RELEASE','app_image_id':app,'model_image_id':model,'archive_bytes_verified':'PASS','trusted_evidence_bytes_match':'PASS','evidence_provenance':'CALLER_MUST_AUTHENTICATE','runtime_reimport':'NOT_RUN','notice_legal_review':'REQUIRED','redistribution_authorized':False,'release_authorized':False}

if __name__=='__main__':
    if len(sys.argv)!=4:raise SystemExit('Usage: verify_maritime_transfer.py CANDIDATE_ZIP TRUSTED_REPORT TRUSTED_ACCEPTED_MANIFEST')
    print(json.dumps(verify_transport(sys.argv[1],pathlib.Path(sys.argv[2]).read_bytes(),pathlib.Path(sys.argv[3]).read_bytes()),indent=2))
