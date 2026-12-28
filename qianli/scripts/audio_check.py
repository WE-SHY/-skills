"""只读本地音轨元数据。核对 48 kHz，不重采样、不推断原生来源。"""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import wave


def rates(path):
    if not path.is_file():
        raise ValueError('请选择已有的本地媒体文件')
    if path.suffix.lower()=='.wav':
        try:
            with wave.open(str(path),'rb') as audio:
                if not audio.getnframes():
                    raise ValueError('空音轨')
                return [audio.getframerate()]
        except (wave.Error,EOFError):
            pass
    tool = shutil.which('ffprobe')
    if not tool:
        raise ValueError('该格式需要 ffprobe；请用播放器媒体信息核对，或提供未转码的 PCM WAV')
    info = subprocess.run([tool,'-v','error','-protocol_whitelist','file','-select_streams','a',
                           '-show_entries','stream=sample_rate','-of','json',str(path.resolve())],
                          capture_output=True,timeout=30,check=True)
    return [int(t['sample_rate']) for t in json.loads(info.stdout)['streams']]


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('media',type=Path)
    try:
        found = rates(ap.parse_args().media)
    except (ValueError,TypeError,KeyError,OSError,subprocess.SubprocessError) as exc:
        sys.exit(f'未核验：{exc}')
    if not found:
        sys.exit('无音轨，无法满足有声验收目标。')
    print('；'.join(f'音轨 {i}：{r} Hz' for i,r in enumerate(found,1)))
    if any(r!=48000 for r in found):
        sys.exit('未全部达到 48 kHz。如需重采样，请标注后期处理。')
    print('所查音轨采样率为 48 kHz；来源、发音和同步仍需另验。')
