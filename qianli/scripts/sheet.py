"""潜力：按参数顺序排三联或九宫格，不裁图、不覆盖。"""
import argparse
from pathlib import Path
import sys
try:
    from PIL import Image, ImageOps
except ImportError:
    sys.exit('拼版需要 Pillow 10 或以上版本。没有依赖时仍可使用文字分镜。')


def assemble(paths, output, ratio, width, gap, vertical=False):
    if len(paths) not in (3,9) or (vertical and len(paths)!=3):
        raise ValueError('需要 3 或 9 张源图；仅三联可用 --vertical')
    if len({p.resolve() for p in paths}) != len(paths):
        raise ValueError('请逐镜提供独立源图，路径不可重复')
    if output.suffix.lower() != '.png' or output.exists():
        raise ValueError('输出须为尚不存在的 PNG 文件')
    if not 120 <= width <= 1800 or not 0 <= gap <= 100:
        raise ValueError('单格宽度 120–1800，间距 0–100 像素')
    a,b = map(int,ratio.split(':'))
    height = round(width*b/a)
    cols = 1 if vertical else 3
    rows = len(paths)//cols
    size = (cols*width+(cols-1)*gap,rows*height+(rows-1)*gap)
    canvas = Image.new('RGB',size,'#121516')
    for i,path in enumerate(paths):
        with Image.open(path) as img:
            if getattr(img,'is_animated',False):
                raise ValueError(f'第 {i+1} 张须为静态图片')
            tile = ImageOps.exif_transpose(img).convert('RGBA')
            tile = ImageOps.contain(tile,(width,height),Image.Resampling.LANCZOS)
            x = (i%cols)*(width+gap)+(width-tile.width)//2
            y = (i//cols)*(height+gap)+(height-tile.height)//2
            canvas.paste(tile,(x,y),tile)
    output.parent.mkdir(exist_ok=True,parents=True)
    with output.open('xb') as stream:
        canvas.save(stream,format='PNG')
    with Image.open(output) as img:
        if img.size != size:
            raise ValueError('拼版尺寸不符')
        img.verify()
    return size


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('images',nargs='+',type=Path)
    cli.add_argument('--out',required=True,type=Path)
    cli.add_argument('--ratio',choices=['9:16','16:9','21:9'],default='16:9')
    cli.add_argument('--width',type=int,default=960)
    cli.add_argument('--gap',type=int,default=8)
    cli.add_argument('--vertical',action='store_true')
    args = cli.parse_args()
    try:
        w,h = assemble(args.images,args.out,args.ratio,args.width,args.gap,args.vertical)
        print(f'{len(args.images)} 格，{w} × {h} 像素：{args.out}')
    except (OSError,ValueError,Image.DecompressionBombError) as exc:
        sys.exit(f'未完成拼版：{exc}')
