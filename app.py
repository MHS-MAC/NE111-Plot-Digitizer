"""NE111 Plot Digitizer: three-point affine calibration and manual data extraction."""
import csv
import hashlib
import io
import math

import numpy as np
import pandas as pd
import streamlit as st
from PIL import Image, ImageDraw, ImageFont, ImageOps
from streamlit_image_coordinates import streamlit_image_coordinates

COLORS = ['#0072B2', '#D55E00', '#009E73', '#CC79A7', '#E69F00', '#6F42C1', '#56B4E9', '#8B4513']


def calibration(points, values, logs):
    """Map image pixels to linear or log10 axis coordinates using an affine basis."""
    p = np.asarray(points, dtype=float)
    basis = np.column_stack((p[1] - p[0], p[2] - p[0]))
    lengths = np.linalg.norm(basis, axis=0)
    if min(lengths) < 2 or abs(np.linalg.det(basis)) / np.prod(lengths) < 0.03:
        raise ValueError('Choose three distinct, non-collinear reference points.')
    a = np.asarray(values, dtype=float).reshape(2, 2).copy()
    for i, log in enumerate(logs):
        if log:
            if np.any(a[i] <= 0):
                raise ValueError('Logarithmic reference values must be positive.')
            a[i] = np.log10(a[i])
    delta = a[:, 1] - a[:, 0]
    if np.any(delta == 0) or not np.isfinite(a).all():
        raise ValueError('Each axis needs two distinct, finite reference values.')
    return p[0], basis, a[:, 0], delta, logs


def pixel_to_data(pixel, cal):
    origin, basis, start, delta, logs = cal
    value = start + delta * np.linalg.solve(basis, np.asarray(pixel) - origin)
    return [float(10 ** v if log else v) for v, log in zip(value, logs)]


def data_to_pixel(value, cal):
    origin, basis, start, delta, logs = cal
    transformed = np.asarray([math.log10(v) if log else v for v, log in zip(value, logs)])
    return origin + basis @ ((transformed - start) / delta)


def csv_bytes(datasets, xlabel, ylabel):
    output = io.StringIO(newline='')
    writer = csv.writer(output)
    writer.writerow([v for d in datasets for v in (d['name'], '')])
    writer.writerow([v for d in datasets for v in (xlabel, ylabel)])
    for i in range(max((len(d['points']) for d in datasets), default=0)):
        writer.writerow([v for d in datasets for v in (d['points'][i] if i < len(d['points']) else ('', ''))])
    return output.getvalue().encode('utf-8')


def decode_image(raw):
    with Image.open(io.BytesIO(raw)) as im:
        im.seek(0)
        im = ImageOps.exif_transpose(im)
        if im.width < 2 or im.height < 2:
            raise ValueError('Image is too small.')
        rgba = im.convert('RGBA')
        background = Image.new('RGBA', rgba.size, 'white')
        background.alpha_composite(rgba)
        return background.convert('RGB')


def demo_image():
    im = Image.new('RGB', (900, 560), 'white')
    d = ImageDraw.Draw(im)
    font = ImageFont.load_default(size=19)
    for i in range(11):
        x = 90 + 72*i
        d.line((x, 55, x, 480), fill='#e1e7ee', width=1)
        d.text((x, 492), str(i), fill='#263648', font=font, anchor='mt')
    for i in range(6):
        y = 480-85*i
        d.line((90,y,810,y), fill='#e1e7ee', width=1)
        d.text((78,y), str(i*10), fill='#263648', font=font, anchor='rm')
    d.line((90,55,90,480,810,480), fill='#263648', width=3)
    for vals, color in [([5, 9, 14, 18, 25, 29, 33, 38, 42, 45, 48], '#204f82'), ([3, 5, 7, 10, 12, 15, 17, 20, 22, 25, 28], '#bd5c26')]:
        pts = [(90+72*i,480-8.5*v) for i,v in enumerate(vals)]
        d.line(pts, fill=color, width=3)
        for x,y in pts:
            d.ellipse((x-4,y-4,x+4,y+4), fill=color)
    d.text((450,20),'Example plot', font=font, fill='#263648', anchor='mt')
    d.text((450,535),'Time (s)', font=font, fill='#263648', anchor='mm')
    return im


def fresh_dataset(idx):
    return {'id': idx, 'name': f'Dataset {idx}', 'color': COLORS[(idx-1) % len(COLORS)] if idx <= len(COLORS) else '#%06x' % ((idx*2654435761) & 0xffffff), 'points': []}


def reset_workspace(source, image):
    st.session_state.update(source=source, image=image, refs=[], cal=None, datasets=[fresh_dataset(1)], active=1, next_id=2, click_rev=0, table_rev=0, view_rev=st.session_state.get('view_rev',0)+1)


def bump_table():
    st.session_state.table_rev += 1


def render_plot(image, crop, refs, datasets, cal, max_width, active):
    """Draw markers after resizing so they stay legible at all zoom levels."""
    x0,y0,x1,y1 = crop
    w,h = x1-x0,y1-y0
    scale = min(max_width/w, 1000/h, 4.0)
    out = image.crop(crop).resize((max(1,round(w*scale)), max(1,round(h*scale))), Image.Resampling.LANCZOS)
    sx,sy = out.width/w,out.height/h
    draw = ImageDraw.Draw(out)
    font = ImageFont.load_default(size=14)
    def local(p):
        return ((p[0]-x0)*sx,(p[1]-y0)*sy)
    if len(refs) >= 2:
        draw.line([local(refs[0]),local(refs[1])], fill='#008b8b', width=2)
    if len(refs) == 3:
        draw.line([local(refs[0]),local(refs[2])], fill='#008b8b', width=2)
    for i,p in enumerate(refs):
        x,y = local(p)
        if 0 <= x < out.width and 0 <= y < out.height:
            draw.line((x-9,y,x+9,y),fill='#008b8b',width=3)
            draw.line((x,y-9,x,y+9),fill='#008b8b',width=3)
            draw.text((x+10,y-14),['O','X','Y'][i],fill='#005c5c',font=font,stroke_width=2,stroke_fill='white')
    if cal is not None:
        for d in datasets:
            for p in d['points']:
                try:
                    x,y = local(data_to_pixel(p,cal))
                    if not (0 <= x < out.width and 0 <= y < out.height):
                        continue
                    r = 5 if d['id']==active else 4
                    draw.ellipse((x-r-1,y-r-1,x+r+1,y+r+1),fill='white')
                    draw.ellipse((x-r,y-r,x+r,y+r),fill=d['color'])
                except (ValueError, OverflowError):
                    pass
    return out


def main():
    st.set_page_config(page_title='PlotTrace | Plot Digitizer', page_icon='📈', layout='wide')
    st.markdown('''<style>
      .block-container {max-width: 1500px; padding-top: 2rem;}
      [data-testid="stMetric"] {border: 1px solid #8899aa45; border-radius: 12px; padding: 12px;}
      [data-testid="stCaptionContainer"] {line-height: 1.5;}
      .st-key-workspace {border-radius: 14px;}
    </style>''', unsafe_allow_html=True)
    st.title('PlotTrace')
    st.caption('PLOT DIGITIZER  /  NE111  •  Convert graph images into reusable numerical data.')
    with st.sidebar:
        st.header('1 · Load a plot')
        uploaded = st.file_uploader('Upload a graph image', type=['png','jpg','jpeg','gif','tif','tiff','bmp'], help='Colour and grayscale supported. For multi-frame images, the first frame is used.')
        demo = st.button('Try an example plot', use_container_width=True)
        st.caption('PNG · JPEG · GIF · TIFF · BMP')
        if uploaded is not None and not demo:
            raw = uploaded.getvalue()
            source = hashlib.sha256(raw).hexdigest()
            if source != st.session_state.get('last_upload'):
                try:
                    reset_workspace(source, decode_image(raw))
                    st.session_state.last_upload = source
                except Exception as exc:
                    st.error(f'Could not open image: {exc}')
        if demo:
            reset_workspace('demo', demo_image())
        if uploaded is None:
            st.session_state.pop('last_upload',None)
    s = st.session_state
    if 'image' not in s:
        st.info('Upload a plot in the sidebar, or try the built-in example to explore the workflow.')
        st.markdown('**How it works:** Load → Calibrate → Collect → Export')
        st.image(demo_image(), caption='Example of a graph you can digitize', width=720)
        return
    image = s.image
    rev = s.view_rev
    with st.sidebar:
        st.divider()
        st.header('2 · Axis calibration')
        st.caption('Pick the axes intersection (O), then a known X point and a known Y point. O does not have to be zero.')
        xscale = st.selectbox('X axis scale', ['Linear','Logarithmic'], key=f'xs{rev}')
        yscale = st.selectbox('Y axis scale', ['Linear','Logarithmic'], key=f'ys{rev}')
        logs = (xscale=='Logarithmic',yscale=='Logarithmic')
        a,b = st.columns(2)
        with a:
            x0 = st.number_input('X at O', value=1.0 if logs[0] else 0.0, format='%.10g', key=f'x0{rev}{logs[0]}')
            y0 = st.number_input('Y at O', value=1.0 if logs[1] else 0.0, format='%.10g', key=f'y0{rev}{logs[1]}')
        with b:
            x1 = st.number_input('X at X', value=10.0, format='%.10g', key=f'x1{rev}{logs[0]}')
            y1 = st.number_input('Y at Y', value=50.0, format='%.10g', key=f'y1{rev}{logs[1]}')
        signature = (tuple(map(tuple,s.refs)),x0,x1,y0,y1,logs)
        if s.cal is not None and signature != s.get('cal_signature'):
            st.warning('Reference values changed. Apply calibration to use them; existing data will be reprojected from its previous pixel positions.')
        if st.button('Apply calibration', type='primary', disabled=len(s.refs)!=3, use_container_width=True):
            try:
                new = calibration(s.refs,(x0,x1,y0,y1),logs)
                if s.cal is not None:
                    converted = [[pixel_to_data(data_to_pixel(p,s.cal),new) for p in d['points']] for d in s.datasets]
                    if not all(np.isfinite(p).all() for group in converted for p in group):
                        raise ValueError('Recalibration produced non-finite values.')
                    for d,points in zip(s.datasets,converted):
                        d['points']=points
                s.cal = new
                s.cal_signature = signature
                bump_table()
                s.click_rev += 1
                st.rerun()
            except (ValueError,OverflowError,np.linalg.LinAlgError) as exc:
                st.error(str(exc))
        a,b=st.columns(2)
        if a.button('Undo reference', disabled=not s.refs, use_container_width=True):
            s.refs.pop(); s.click_rev += 1; st.rerun()
        if b.button('Repick axes', use_container_width=True):
            s.refs=[]; s.click_rev += 1; st.rerun()
        if s.cal is not None:
            st.success('Calibration applied')
        st.divider()
        st.header('3 · Export labels')
        xlabel = st.text_input('X axis label', 'X', key=f'xlabel{rev}') or 'X'
        ylabel = st.text_input('Y axis label', 'Y', key=f'ylabel{rev}') or 'Y'
    total = sum(len(d['points']) for d in s.datasets)
    m1,m2,m3=st.columns(3)
    m1.metric('Calibration', 'Ready' if s.cal is not None else f'{len(s.refs)}/3 points')
    m2.metric('Datasets',len(s.datasets))
    m3.metric('Collected points',total)
    left,right=st.columns([2.15,1],gap='large')
    with right:
        st.subheader('Datasets')
        if st.button('＋ New dataset', use_container_width=True):
            d=fresh_dataset(s.next_id); s.next_id+=1; s.datasets.append(d); s.active=d['id']; s.click_rev+=1; bump_table(); st.rerun()
        ids=[d['id'] for d in s.datasets]
        selected=st.selectbox('Active dataset',ids,index=ids.index(s.active),format_func=lambda i: next(d['name'] for d in s.datasets if d['id']==i),key=f'active{rev}_{s.next_id}_{s.active}')
        if selected!=s.active:
            s.active=selected; s.click_rev+=1; st.rerun()
        active=next(d for d in s.datasets if d['id']==s.active)
        name=st.text_input('Dataset name',active['name'],key=f'name{rev}_{active["id"]}')
        active['name']=name.strip() or f'Dataset {active["id"]}'
        for d in s.datasets:
            st.markdown(f'<span style="display:inline-block;width:12px;height:12px;border-radius:50%;background:{d["color"]}"></span> **{html_escape(d["name"])}** · {len(d["points"])} points',unsafe_allow_html=True)
        a,b=st.columns(2)
        if a.button('Undo point',disabled=not active['points'],use_container_width=True):
            active['points'].pop(); bump_table(); s.click_rev+=1; st.rerun()
        if b.button('Delete dataset',use_container_width=True):
            s.datasets.remove(active)
            if not s.datasets:
                s.datasets.append(fresh_dataset(s.next_id)); s.next_id+=1
            s.active=s.datasets[0]['id']; bump_table(); s.click_rev+=1; st.rerun()
        st.divider()
        st.subheader('Live data table')
        st.caption('Edit a coordinate to move its marker. Select rows to delete them, or add new rows.')
        frame=pd.DataFrame(active['points'],columns=['x','y'],dtype=float)
        edited=st.data_editor(frame,hide_index=True,num_rows='dynamic',use_container_width=True,key=f'editor{rev}_{active["id"]}_{s.table_rev}',column_config={'x':st.column_config.NumberColumn(f'X · {xlabel}',format='%.8g',required=True),'y':st.column_config.NumberColumn(f'Y · {ylabel}',format='%.8g',required=True)},disabled=s.cal is None)
        if s.cal is not None:
            if edited.isna().any().any():
                st.warning('Complete both coordinates in each row to apply your edits.')
            else:
                points=edited[['x','y']].to_numpy(dtype=float)
                valid=np.isfinite(points).all() and all(not log or np.all(points[:,i]>0) for i,log in enumerate(s.cal[-1]))
                if not valid:
                    st.error('Coordinates must be finite and positive on logarithmic axes.')
                elif points.tolist()!=active['points']:
                    active['points']=points.tolist(); bump_table(); s.click_rev+=1; st.rerun()
        st.divider()
        st.download_button('Download all datasets · CSV',csv_bytes(s.datasets,xlabel,ylabel),'digitized_data.csv','text/csv',type='primary',use_container_width=True,disabled=not total)
        with st.expander('CSV preview'):
            st.code(csv_bytes(s.datasets,xlabel,ylabel).decode('utf-8')[:4000],language='text')
    with left:
        st.subheader('Plot workspace')
        if len(s.refs)<3:
            instructions=['Click O: the intersection of the reference axes.','Click X: a known point along the X axis.','Click Y: a known point along the Y axis.']
            st.info(instructions[len(s.refs)])
        elif s.cal is None or signature!=s.get('cal_signature'):
            st.info('Check your reference values in the sidebar, then select Apply calibration.')
        else:
            st.success(f'Digitizing {active["name"]} — click each data point on the graph.')
        zoom=st.slider('Zoom',1.0,8.0,1.0,0.5,key=f'zoom{rev}')
        w,h=image.size
        cw,ch=max(2,round(w/zoom)),max(2,round(h/zoom))
        if zoom>1:
            a,b=st.columns(2)
            panx=a.slider('Horizontal position',0.0,1.0,0.5,0.01,key=f'panx{rev}')
            pany=b.slider('Vertical position',0.0,1.0,0.5,0.01,key=f'pany{rev}')
        else:
            panx=pany=0
        ox,oy=round((w-cw)*panx),round((h-ch)*pany)
        crop=(ox,oy,ox+cw,oy+ch)
        rendered=render_plot(image,crop,s.refs,s.datasets,s.cal,1000,s.active)
        event=streamlit_image_coordinates(rendered,use_column_width=True,key=f'plot{rev}_{s.click_rev}_{crop}')
        if event is not None:
            ew,eh=event.get('width',rendered.width),event.get('height',rendered.height)
            if ew and eh:
                pixel=(ox+float(event['x'])*cw/ew,oy+float(event['y'])*ch/eh)
                if len(s.refs)<3:
                    s.refs.append(pixel)
                elif s.cal is not None and signature==s.get('cal_signature'):
                    try:
                        point=pixel_to_data(pixel,s.cal)
                        if not np.isfinite(point).all() or any(log and v<=0 for v,log in zip(point,s.cal[-1])):
                            raise ValueError('Point is outside the representable numerical range.')
                        active['points'].append(point); bump_table()
                    except (ValueError,OverflowError):
                        s.click_error='This point is outside the representable numerical range.'
                s.click_rev+=1; st.rerun()
        if s.get('click_error'):
            st.error(s.pop('click_error'))
        st.caption(f'Original image: {w} × {h} px · Zoom: {zoom:g}× · Teal crosses show calibration references.')
        with st.expander('Calibration help'):
            st.write('Use the intersection of two reference lines as O, a known point in the X direction as X, and a known point in the Y direction as Y. Enter their true values in the sidebar. The three-point affine transform accounts for rotation and skew. For logarithmic axes, enter the actual positive tick values, not their logarithms. For best accuracy, choose reference points far apart.')
    st.divider()
    st.caption('PlotTrace · Manual plot extraction · All processing occurs within the app session.')


def html_escape(value):
    import html
    return html.escape(value)


if __name__=='__main__':
    main()
