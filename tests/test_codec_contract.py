import unittest
from codec_contract import verify

GOOD={"libavcodec.so.62":"/usr/lib/x86_64-linux-gnu/libavcodec.so.62.11", "libavformat.so.62":"/usr/lib/x86_64-linux-gnu/libavformat.so.62.3", "libavutil.so.60":"/usr/lib/x86_64-linux-gnu/libavutil.so.60.8", "libswscale.so.9":"/usr/lib/x86_64-linux-gnu/libswscale.so.9.1"}
OWNERS={v:k.split('.')[0].replace('lib','lib',1)+k.split('.')[-1] for k,v in GOOD.items()}
class Contract(unittest.TestCase):
    def test_distribution_links_are_accepted(self):
        self.assertEqual(verify(GOOD,OWNERS,[]),sorted(GOOD))
    def test_reject_bundled_codec_even_with_system_links(self):
        with self.assertRaises(ValueError):verify(GOOD,OWNERS,['opencv_python_headless.libs/libavcodec-abcd.so.62'])
    def test_reject_missing_codec_family(self):
        links=dict(GOOD);links.pop('libavformat.so.62')
        with self.assertRaises(ValueError):verify(links,OWNERS,[])
    def test_reject_unowned_or_local_codec(self):
        for path in ['/opt/runtime/libavcodec.so.62','/usr/local/lib/libavcodec.so.62','/usr/lib/x86_64-linux-gnu/libavcodec.so.62.12']:
            links=dict(GOOD);links['libavcodec.so.62']=path
            with self.assertRaises(ValueError):verify(links,OWNERS,[])
    def test_reject_wrong_owner(self):
        owners=dict(OWNERS);owners[GOOD['libavcodec.so.62']]='unrelated'
        with self.assertRaises(ValueError):verify(GOOD,owners,[])
    def test_reject_other_bundled_ffmpeg_library(self):
        with self.assertRaises(ValueError):verify(GOOD,OWNERS,['cv2/vendor/libswresample-123.so.6'])
