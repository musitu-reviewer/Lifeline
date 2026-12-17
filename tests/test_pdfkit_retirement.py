import unittest
from ci.verify_pdfkit_retirement import retirement_report

IMAGE = 'sha256:' + 'a'*64

def fixture():
    return dict(image_id=IMAGE, expected_image=IMAGE,
                python_inventory={'frappe':'16.65.0','plutoprint':'0.23.0'},
                trivy={'Results':[{'Type':'python-pkg','Packages':[{'Name':'frappe','Version':'16.65.0'},{'Name':'plutoprint','Version':'0.23.0'}]}]},
                syft={'artifacts':[{'name':'frappe','version':'16.65.0','type':'python'},{'name':'plutoprint','version':'0.23.0','type':'python'}]},
                grype={'matches':[],'ignoredMatches':[]})

class RetirementTests(unittest.TestCase):
    def test_clean_candidate(self):
        self.assertTrue(retirement_report(**fixture())['retired_from_package_evidence'])
    def test_installed_pdfkit_without_findings(self):
        f=fixture(); f['python_inventory']['PDFKit']='1.0.0'
        self.assertFalse(retirement_report(**f)['retired_from_package_evidence'])
    def test_scanner_only_pdfkit(self):
        for scanner in ('trivy','syft','grype'):
            with self.subTest(scanner=scanner):
                f=fixture()
                if scanner=='trivy': f[scanner]['Results'][0]['Packages'].append({'Name':'pdfkit','Version':'1.0.0'})
                if scanner=='syft': f[scanner]['artifacts'].append({'name':'PDFKIT','version':'1.0.0'})
                if scanner=='grype': f[scanner]['matches'].append({'artifact':{'name':'pdfkit'}})
                self.assertFalse(retirement_report(**f)['retired_from_package_evidence'])
    def test_missing_inventory_not_absence(self):
        f=fixture(); f['trivy']['Results']=[]
        self.assertFalse(retirement_report(**f)['retired_from_package_evidence'])
    def test_missing_distribution_coverage(self):
        f=fixture(); f['python_inventory']['pypdf']='6.0.0'
        self.assertFalse(retirement_report(**f)['retired_from_package_evidence'])
    def test_version_mismatch(self):
        f=fixture(); f['trivy']['Results'][0]['Packages'][0]['Version']='0.0.0'
        self.assertFalse(retirement_report(**f)['retired_from_package_evidence'])
    def test_system_package_alias(self):
        f=fixture(); f['syft']['artifacts'].append({'name':'python3-pdfkit','version':'1.0.0','type':'deb'})
        self.assertFalse(retirement_report(**f)['retired_from_package_evidence'])
    def test_wrong_image(self):
        f=fixture(); f['image_id']='sha256:'+'b'*64
        self.assertFalse(retirement_report(**f)['retired_from_package_evidence'])
    def test_ignored_matches_not_admitted(self):
        f=fixture(); f['grype']['ignoredMatches']=[{'artifact':{'name':'other'}}]
        self.assertFalse(retirement_report(**f)['retired_from_package_evidence'])
    def test_scope_never_release(self):
        self.assertIs(retirement_report(**fixture())['release_authorized'],False)

if __name__=='__main__': unittest.main()
