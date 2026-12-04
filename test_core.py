"""Run numerical checks without starting the Streamlit interface."""
import ast
import csv
import io
import math
from pathlib import Path
import numpy as np
from PIL import Image, ImageOps

# Load the pure functions only; no Streamlit runtime needed.
source = ast.parse(Path(__file__).with_name('app.py').read_text())
names = {'calibration','pixel_to_data','data_to_pixel','csv_bytes','decode_image'}
module = ast.Module(body=[n for n in source.body if isinstance(n,ast.FunctionDef) and n.name in names],type_ignores=[])
exec(compile(module,'app.py','exec'))

for angle in (0, 13, -18):
    t=math.radians(angle)
    R=np.array([[math.cos(t),-math.sin(t)],[math.sin(t),math.cos(t)]])
    o=np.array([250,300]); x=R@np.array([300,0]); y=R@np.array([0,-200]); refs=[o,o+x,o+y]
    for logs in ((False,False),(True,False),(False,True),(True,True)):
        values=(1,100,10,1000)
        cal=calibration(refs,values,logs)
        midpoint=o+0.5*x+0.5*y
        expected=[10 if logs[0] else 50.5,100 if logs[1] else 505]
        assert np.allclose(pixel_to_data(midpoint,cal),expected)
        assert np.allclose(data_to_pixel(expected,cal),midpoint)
for fmt in ['PNG','JPEG','GIF','TIFF']:
    for mode in ['L','RGB']:
        b=io.BytesIO(); Image.new(mode,(40,30)).save(b,format=fmt)
        assert decode_image(b.getvalue()).size==(40,30)
        assert decode_image(b.getvalue()).mode=='RGB'
rows=list(csv.reader(io.StringIO(csv_bytes([{'name':'A','points':[[1,2],[3,4]]},{'name':'B','points':[[5,6]]}],'Time','Signal').decode())))
assert rows==[['A','','B',''],['Time','Signal','Time','Signal'],['1','2','5','6'],['3','4','','']]
for refs,values,logs in [([(0,0),(1,0),(2,0)],(0,1,0,1),(False,False)), ([(0,0),(100,0),(0,100)],(0,1,1,10),(True,True)), ([(0,0),(100,0),(0,100)],(1,1,1,10),(False,False))]:
    try: calibration(refs,values,logs)
    except ValueError: pass
    else: raise AssertionError('Invalid calibration accepted')
print('PASS: 12 rotated/linear/log calibration and inverse cases; 8 image-format/mode cases; CSV layout; 3 invalid-calibration cases.')
