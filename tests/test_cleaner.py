import io, struct, unittest, tempfile, subprocess, threading, json, urllib.request, urllib.error
from pathlib import Path
from cleaner import analyze, MediaError, PNG, png_chunk, jpeg_segment, tools_available
from app import Handler, TOKEN, ThreadingHTTPServer
try:
    from PIL import Image,PngImagePlugin
except ImportError:
    Image=None
def sample(fmt,**kw):
    buf=io.BytesIO(); Image.new('RGB',(24,16),(90,120,170)).save(buf,format=fmt,**kw); return buf.getvalue()
def pixels(b):
    im=Image.open(io.BytesIO(b));return im.size,im.convert('RGBA').tobytes()
@unittest.skipUnless(Image,'Pillow optional for generated test fixtures')
class ImageTests(unittest.TestCase):
    def test_png(self):
        meta=PngImagePlugin.PngInfo();meta.add_text('workflow','test generator');meta.add_text('prompt','synthetic prompt');meta.add_itxt('Software','sample editor')
        original=sample('PNG',pnginfo=meta); clean,report=analyze(original,'x.png',True)
        self.assertEqual(len(report['metadata']),3);self.assertNotIn(b'synthetic prompt',clean);self.assertEqual(pixels(original),pixels(clean))
        self.assertEqual(analyze(clean,'x.png')[1]['metadata'],[])
    def test_jpeg_orientation(self):
        exif=Image.Exif();exif[274]=6;exif[305]='Generator test';exif[271]='Camera'
        original=sample('JPEG',exif=exif);clean,report=analyze(original,'x.jpg',True)
        self.assertEqual(pixels(original),pixels(clean));self.assertEqual(Image.open(io.BytesIO(clean)).getexif()[274],6);self.assertNotIn(305,Image.open(io.BytesIO(clean)).getexif())
    def test_jpeg_xmp_and_comment(self):
        original=sample('JPEG');original=original[:2]+jpeg_segment(225,b'http://ns.adobe.com/xap/1.0/\0creator tool')+jpeg_segment(254,b'AI prompt text')+original[2:]
        clean,report=analyze(original,'x.jpg',True);self.assertEqual(pixels(original),pixels(clean));self.assertNotIn(b'creator tool',clean);self.assertNotIn(b'AI prompt text',clean)
    def test_progressive_jpeg(self):
        original=sample('JPEG',progressive=True);clean,_=analyze(original,'x.jpg',True);self.assertEqual(pixels(original),pixels(clean))
    def test_webp(self):
        exif=Image.Exif();exif[305]='sample generator'
        original=sample('WEBP',lossless=True,exif=exif.tobytes(),xmp=b'<xmp>workflow</xmp>');clean,report=analyze(original,'x.webp',True)
        self.assertEqual(pixels(original),pixels(clean));self.assertNotIn(b'workflow',clean);self.assertEqual(analyze(clean,'x.webp')[1]['metadata'],[])
    def test_png_provenance(self):
        original=sample('PNG');protected=original[:33]+png_chunk(b'caBX',b'fixture')+original[33:]
        self.assertTrue(analyze(protected,'x.png')[1]['protected'])
        with self.assertRaises(MediaError):analyze(protected,'x.png',True)
    def test_jpeg_provenance(self):
        original=sample('JPEG');protected=original[:2]+jpeg_segment(235,b'JP\0\0fixture')+original[2:]
        self.assertTrue(analyze(protected,'x.jpg')[1]['protected'])
        with self.assertRaises(MediaError):analyze(protected,'x.jpg',True)
    def test_truncated(self):
        with self.assertRaises(MediaError):analyze(sample('PNG')[:-8],'x.png',True)
    def test_invalid_jpeg(self):
        with self.assertRaises(MediaError): analyze(b'\xff\xd8\xff\xd9','x.jpg',True)
class OtherTests(unittest.TestCase):
    def test_invalid(self):
        with self.assertRaises(MediaError):analyze(b'<script>', 'x.png',True)
    @unittest.skipUnless(tools_available(),'optional ffmpeg')
    def test_video(self):
        with tempfile.TemporaryDirectory() as d:
            orig=Path(d)/'v.mp4';out=Path(d)/'clean.mp4'
            subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=c=blue:s=32x32:r=5:d=1','-c:v','libx264','-metadata','title=Sample private title','-metadata','comment=Synthetic workflow','-y',str(orig)],check=True,capture_output=True)
            data=orig.read_bytes();clean,report=analyze(data,'v.mp4',True);out.write_bytes(clean)
            self.assertNotIn(b'Sample private title',clean);self.assertNotIn(b'Synthetic workflow',clean)
            def hash_stream(p):return subprocess.check_output(['ffmpeg','-v','error','-i',str(p),'-map','0:v:0','-f','hash','-hash','sha256','-'])
            self.assertEqual(hash_stream(orig),hash_stream(out))
    @unittest.skipUnless(Image,'Pillow optional')
    def test_local_http(self):
        server=ThreadingHTTPServer(('127.0.0.1',0),Handler);t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
        base=f'http://127.0.0.1:{server.server_port}'
        try:
            self.assertIn(b'Metadata Studio',urllib.request.urlopen(base+'/').read())
            data=sample('PNG');req=urllib.request.Request(base+'/inspect?name=x.png',data=data,headers={'X-Local-Token':TOKEN})
            report=json.loads(urllib.request.urlopen(req).read());self.assertEqual(report['format'],'PNG')
            req=urllib.request.Request(base+'/clean?name=x.png',data=data,headers={'X-Local-Token':TOKEN})
            self.assertEqual(pixels(urllib.request.urlopen(req).read()),pixels(data))
            with self.assertRaises(urllib.error.HTTPError) as cm:urllib.request.urlopen(urllib.request.Request(base+'/clean?name=x.png',data=data))
            self.assertEqual(cm.exception.code,403)
        finally:server.shutdown();server.server_close();t.join()
if __name__=='__main__':unittest.main()
