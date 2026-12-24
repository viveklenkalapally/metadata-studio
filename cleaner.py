"""Local byte-preserving image metadata cleaner. No third-party Python packages."""
import struct, zlib, hashlib, json, shutil, subprocess, tempfile
from pathlib import Path

class MediaError(ValueError): pass

PNG=b'\x89PNG\r\n\x1a\n'
C2PA_UUID=bytes.fromhex('d8fec3d61b0e483c92975828877ec481')
AI_WORDS=('prompt','workflow','parameters','generator','software','diffusion','comfyui','midjourney','dall-e','openai','ai-generated','ai generated','adobe firefly','generative','synthid','digital source type')
def field(kind, detail='', size=0):
    return {'kind':kind,'detail':detail[:160],'bytes':size,'ai_hint':any(x in (kind+' '+detail).lower() for x in AI_WORDS)}
def orientation(exif):
    t=exif[6:] if exif.startswith(b'Exif\0\0') else exif
    try:
        order={'II':'<','MM':'>'}[t[:2].decode('ascii')]
        if struct.unpack_from(order+'H',t,2)[0]!=42: raise ValueError()
        offset=struct.unpack_from(order+'I',t,4)[0]; n=struct.unpack_from(order+'H',t,offset)[0]
        if n>4096: raise ValueError()
        for i in range(n):
            at=offset+2+12*i; tag,typ,count=struct.unpack_from(order+'HHI',t,at)
            if tag==274 and typ==3 and count==1:
                v=struct.unpack_from(order+'H',t,at+8)[0]
                return v if 1<=v<=8 else 1
        return 1
    except Exception: raise MediaError('Malformed EXIF; original left unchanged.')
def orient_exif(v):
    return b'II'+struct.pack('<HIH',42,8,1)+struct.pack('<HHIHH',274,3,1,v,0)+b'\0'*4
def protected(data):
    return b'c2pa' in data.lower() or C2PA_UUID in data or b'jumbf' in data.lower()
def jpeg_segment(marker,payload):
    return b'\xff'+bytes((marker,))+struct.pack('>H',len(payload)+2)+payload
def jpeg(data):
    pos=2; out=[data[:2]]; fields=[]; guards=[]; seen_end=False; seen_scan=False
    while pos<len(data):
        start=pos
        if data[pos]!=255: raise MediaError('Malformed JPEG marker.')
        while pos<len(data) and data[pos]==255: pos+=1
        if pos>=len(data): raise MediaError('Truncated JPEG.')
        marker=data[pos]; pos+=1
        if marker==217:
            out.append(data[start:pos]); seen_end=True
            if pos!=len(data): raise MediaError('JPEG has trailing or multipicture data; original left unchanged.')
            break
        if marker in (216,0) or 208<=marker<=215: raise MediaError('Unexpected JPEG marker.')
        if marker==1: out.append(data[start:pos]); continue
        if pos+2>len(data): raise MediaError('Truncated JPEG segment.')
        length=int.from_bytes(data[pos:pos+2],'big')
        if length<2 or pos+length>len(data): raise MediaError('Invalid JPEG segment.')
        end=pos+length; payload=data[pos+2:end]; raw=data[start:end]; pos=end
        if marker==218:
            seen_scan=True
            q=pos
            while True:
                q=data.find(b'\xff',q)
                if q<0: raise MediaError('Incomplete JPEG scan.')
                k=q+1
                while k<len(data) and data[k]==255: k+=1
                if k>=len(data): raise MediaError('Incomplete JPEG scan.')
                if data[k]==0 or 208<=data[k]<=215: q=k+1; continue
                break
            out.append(raw+data[pos:q]); pos=q; continue
        if marker==235:
            guards.append('JPEG APP11/JUMBF (possible Content Credentials)')
        if marker==226 and payload.startswith(b'MPF\0'):
            guards.append('Multipicture JPEG / auxiliary image')
        if 224<=marker<=239 and marker not in (224,226,238):
            if protected(payload): guards.append('Possible signed provenance in JPEG metadata')
            label='EXIF' if marker==225 and payload.startswith(b'Exif\0\0') else 'XMP' if marker==225 else 'IPTC / edit history' if marker==237 else f'APP{marker-224} metadata'
            if label=='EXIF':
                v=orientation(payload)
                if v!=1: out.append(jpeg_segment(marker,b'Exif\0\0'+orient_exif(v)))
            fields.append(field(label,payload[:150].decode('utf-8','replace').replace('\x00',' '),len(raw)))
        elif marker==254:
            if protected(payload): guards.append('Possible provenance in JPEG comment')
            fields.append(field('Comment',payload[:150].decode('utf-8','replace'),len(raw)))
        else: out.append(raw)
    if not seen_end or not seen_scan: raise MediaError('Unsupported or incomplete JPEG.')
    return b''.join(out),fields,guards

def png_chunk(kind,payload):
    return struct.pack('>I',len(payload))+kind+payload+struct.pack('>I',zlib.crc32(kind+payload)&0xffffffff)
def png(data):
    pos=8; out=[PNG]; fields=[]; guards=[]; seen_end=False; seen_idat=False
    while pos<len(data):
        if pos+12>len(data): raise MediaError('Truncated PNG.')
        size=struct.unpack_from('>I',data,pos)[0]; end=pos+12+size
        if end>len(data): raise MediaError('Invalid PNG chunk.')
        k=data[pos+4:pos+8]; v=data[pos+8:end-4]; raw=data[pos:end]; pos=end
        if (zlib.crc32(k+v)&0xffffffff)!=int.from_bytes(raw[-4:],'big'): raise MediaError('PNG checksum mismatch.')
        if k in (b'caBX',b'c2pa'): guards.append('PNG Content Credentials chunk')
        if k in (b'tEXt',b'zTXt',b'iTXt',b'eXIf',b'tIME'):
            detail=v.split(b'\0',1)[0][:100].decode('latin-1','replace') if k in (b'tEXt',b'zTXt',b'iTXt') else ''
            if protected(v): guards.append('Possible signed provenance in PNG metadata')
            if k==b'eXIf':
                rot=orientation(v)
                if rot!=1: out.append(png_chunk(k,orient_exif(rot)))
            fields.append(field(k.decode('ascii'),detail,len(raw)))
        else: out.append(raw)
        if k==b'IDAT': seen_idat=True
        if k==b'IEND':
            seen_end=True
            if pos!=len(data): raise MediaError('PNG has trailing data; original left unchanged.')
            break
    if not seen_end or not seen_idat or data[12:16]!=b'IHDR': raise MediaError('Incomplete PNG.')
    return b''.join(out),fields,guards

def riff_chunk(k,v):
    return k+struct.pack('<I',len(v))+v+(b'\0' if len(v)%2 else b'')
def webp(data):
    if int.from_bytes(data[4:8],'little')+8!=len(data): raise MediaError('WebP length mismatch.')
    pos=12; chunks=[]; fields=[]; guards=[]
    while pos<len(data):
        if pos+8>len(data): raise MediaError('Truncated WebP chunk.')
        k=data[pos:pos+4]; n=int.from_bytes(data[pos+4:pos+8],'little'); end=pos+8+n+(n%2)
        if end>len(data): raise MediaError('Truncated WebP payload.')
        v=data[pos+8:pos+8+n]; pos=end
        if k.lower() in (b'c2pa',b'jumb') or k in (b'C2PA',b'JUMB'): guards.append('WebP provenance chunk')
        if k in (b'EXIF',b'XMP '):
            if protected(v): guards.append('Possible signed provenance in WebP metadata')
            if k==b'EXIF':
                rot=orientation(v)
                if rot!=1: chunks.append((k,orient_exif(rot)))
            fields.append(field(k.decode('ascii').strip(),v[:100].decode('utf-8','replace').replace('\0',' '),n))
        else: chunks.append((k,v))
    if not any(k in (b'VP8 ',b'VP8L',b'ANMF') for k,v in chunks): raise MediaError('Incomplete WebP.')
    kinds={k for k,v in chunks}; body=b''
    for k,v in chunks:
        if k==b'VP8X':
            if len(v)!=10: raise MediaError('Invalid WebP VP8X.')
            flags=v[0]&~0x0c
            if b'EXIF' in kinds: flags|=0x08
            if b'XMP ' in kinds: flags|=0x04
            v=bytes([flags])+v[1:]
        body+=riff_chunk(k,v)
    return b'RIFF'+struct.pack('<I',4+len(body))+b'WEBP'+body,fields,guards

def image_analysis(data):
    if data.startswith(b'\xff\xd8'): fmt,fn='JPEG',jpeg
    elif data.startswith(PNG): fmt,fn='PNG',png
    elif data[:4]==b'RIFF' and data[8:12]==b'WEBP': fmt,fn='WebP',webp
    else: raise MediaError('Unsupported media. Use JPEG, PNG, WebP, MP4 or MOV.')
    result,fields,guards=fn(data)
    return result,{'format':fmt,'metadata':fields,'protected':sorted(set(guards)),'input_bytes':len(data),'output_bytes':len(result) if not guards else None,'method':'Lossless metadata segment cleanup; encoded image data retained.','sha256':hashlib.sha256(data).hexdigest()}

def executable(name):
    # Prefer the verified user-local binary installed for Metadata Studio.
    if __import__('os').name == 'nt':
        candidate = Path.home() / 'AppData' / 'Local' / 'Programs' / 'MetadataStudio' / 'ffmpeg-9.1-essentials_build' / 'bin' / (name + '.exe')
        if candidate.is_file(): return str(candidate)
    return shutil.which(name)

def tools_available():
    return bool(executable('ffmpeg') and executable('ffprobe'))
def video_probe(path):
    if not tools_available(): raise MediaError('Video support needs FFmpeg and ffprobe on PATH. Images work without them.')
    try:
        r=subprocess.run([executable('ffprobe'),'-v','error','-show_format','-show_streams','-of','json',str(path)],capture_output=True,timeout=30,check=True)
        return json.loads(r.stdout)
    except (subprocess.SubprocessError,ValueError): raise MediaError('Could not inspect this video.')
def video_analysis(data,ext,clean=False):
    if len(data)<12 or data[4:8]!=b'ftyp': raise MediaError('Only MP4 and MOV containers are supported.')
    guards=[]
    if protected(data): guards.append('Possible Content Credentials or provenance marker in video')
    with tempfile.TemporaryDirectory(prefix='metadata-cleaner-') as tmp:
        inp=Path(tmp)/('input'+ext); inp.write_bytes(data)
        info=video_probe(inp); fields=[]
        for label,obj in [('Container',info.get('format',{}))]+[(f"Stream {s.get('index')}",s) for s in info.get('streams',[])]:
            for key,value in obj.get('tags',{}).items():
                fields.append(field(label+': '+key,str(value),len(str(value))))
        result=None
        if clean and not guards:
            output=Path(tmp)/('output'+ext)
            cmd=[executable('ffmpeg'),'-nostdin','-v','error','-i',str(inp),'-map','0:v?','-map','0:a?','-map','0:s?','-map_metadata','-1','-map_metadata:s','-1','-map_chapters','-1','-c','copy','-y',str(output)]
            try: subprocess.run(cmd,capture_output=True,check=True,timeout=180)
            except (subprocess.SubprocessError, OSError): raise MediaError('Video stream copy failed. Original left unchanged.')
            after=video_probe(output)
            if not after.get('streams'): raise MediaError('No playable streams in result.')
            result=output.read_bytes()
        report={'format':ext[1:].upper(),'metadata':fields,'protected':guards,'input_bytes':len(data),'output_bytes':len(result) if result else None,'method':'FFmpeg stream copy without encoding; standard container/stream tags may be recreated. Not a complete forensic scan.','sha256':hashlib.sha256(data).hexdigest()}
        return result,report

def analyze(data,filename,clean=False):
    ext=Path(filename).suffix.lower()
    if ext in ('.mp4','.mov'): output,report=video_analysis(data,ext,clean)
    else: output,report=image_analysis(data)
    if clean and report['protected']: raise MediaError('Possible Content Credentials or special media detected. No altered copy was created.')
    return output,report
