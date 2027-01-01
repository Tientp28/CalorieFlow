"""CalorieFlow Streamlit MVP. Anonymous sessions use an isolated demo DB."""
from datetime import datetime, time as clock_time
from zoneinfo import ZoneInfo
import os
import time
from uuid import uuid4
import pandas as pd
import streamlit as st
from backend import BackendError, CalorieFlow, SQLAlchemyDatabase
from app_support import DemoDatabase, Notices, contextual_notices, trusted_subject, weekly_summary
from energy_profile import render_profile, render_energy_notices

st.set_page_config(page_title='CalorieFlow', page_icon='🌿', layout='wide')
TZ=ZoneInfo('Asia/Ho_Chi_Minh')
MEALS={'Bữa sáng':'breakfast','Bữa trưa':'lunch','Bữa tối':'dinner','Bữa phụ':'snack','Khác':'other'}
MEAL_NAMES={v:k for k,v in MEALS.items()}
CUISINES=['Tất cả','Việt Nam','Nhật Bản','Hoa-Mỹ','Ý-Mỹ','Thái','Quốc tế']


def fmt(value):
    return f'{float(value):,.1f}'.replace(',', ' ').removesuffix('.0')


def energy(low,high):
    return f'{fmt(low)} kcal' if low==high else f'{fmt(low)}–{fmt(high)} kcal'


def portion_label(p):
    brand=f" · {p['brand']}" if p.get('brand') else ''
    grams=f" ({fmt(p['grams'])} g)" if p.get('grams') is not None and p['unit']!='g' else ''
    return f"{p['name_vi']}{brand} · {fmt(p['quantity'])} {p['unit']}{grams} · {energy(p['kcal_min'],p['kcal_max'])}"


def action(func,message):
    try:
        func()
    except BackendError as exc:
        st.warning(str(exc))
    except Exception as exc:
        st.error(f'Không thể xử lý yêu cầu ({type(exc).__name__}). Kiểm tra kết nối/migration.')
    else:
        st.session_state['flash']=message
        st.rerun()


def local_at(day,clock): return datetime.combine(day,clock,TZ)


def stamp(v):
    if isinstance(v,str): v=datetime.fromisoformat(v)
    return v.astimezone(TZ).strftime('%H:%M') if v.tzinfo else v.strftime('%H:%M')


@st.cache_resource(show_spinner=False)
def live_db():
    # Cache only the connection pool, never personal records or identities.
    return SQLAlchemyDatabase()


def get_auth_config():
    try: return bool(st.secrets.get('auth'))
    except (FileNotFoundError,KeyError): return False


st.sidebar.title('🌿 CalorieFlow')
auth_ready=get_auth_config()
try: logged_in=auth_ready and st.user.is_logged_in
except (AttributeError,KeyError): logged_in=False
if logged_in:
    try:
        # Claim values come from the verified OIDC session, not from widgets.
        if time.time()>=float(st.user['exp']):
            st.warning('Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.')
            if st.button('Đăng xuất',key='expired_logout'): st.logout()
            st.stop()
        subject=trusted_subject(st.user['iss'],st.user['sub'])
        cf=CalorieFlow(live_db())
        uid=cf.ensure_user(subject)
    except (KeyError,TypeError,ValueError,RuntimeError) as exc:
        st.error(f'Không thể mở phiên lưu thật ({type(exc).__name__}). Kiểm tra OIDC và DATABASE_URL.')
        if st.button('Đăng xuất',key='failed_logout'): st.logout()
        st.stop()
    except Exception as exc:
        st.error(f'Không kết nối được database ({type(exc).__name__}).')
        if st.button('Đăng xuất',key='failed_db_logout'): st.logout()
        st.stop()
    st.sidebar.success('Neon · Tài khoản đã xác thực')
    if st.sidebar.button('Đăng xuất'): st.logout()
else:
    if 'demo_db' not in st.session_state:
        st.session_state.demo_db=DemoDatabase()
        st.session_state.demo_subject='demo:'+str(uuid4())
    cf=CalorieFlow(st.session_state.demo_db)
    uid=cf.ensure_user(st.session_state.demo_subject)
    st.sidebar.info('Chế độ demo · chỉ lưu trong phiên này')
    if auth_ready and st.sidebar.button('Đăng nhập để lưu nhật ký'): st.login()
    if st.sidebar.button('Xóa dữ liệu demo'):
        st.session_state.demo_db.dispose()
        del st.session_state['demo_db']
        st.rerun()
    if not auth_ready: st.sidebar.caption('Đăng nhập Neon sẽ được bật khi cấu hình OIDC.')

now=datetime.now(TZ)
day=st.sidebar.date_input('Ngày nhật ký',value=now.date(),max_value=now.date())
entry_time=st.sidebar.time_input('Giờ ghi nhận',value=now.time().replace(second=0,microsecond=0) if day==now.date() else clock_time(12))
notices=Notices(cf)
st.title('Nhật ký hôm nay' if day==now.date() else 'Nhật ký dinh dưỡng')
st.caption(day.strftime('%d/%m/%Y')+' · Năng lượng là giá trị tham khảo, không phải chỉ tiêu bắt buộc.')
if 'flash' in st.session_state: st.success(st.session_state.pop('flash'))
try:
    summary=cf.daily_summary(uid,day)
except Exception as exc:
    st.error(f'Không tải được nhật ký ({type(exc).__name__}).'); st.stop()

# Neutral metrics; do not subtract food from exercise or prescribe exercise quotas.
a,b,c=st.columns(3)
a.metric('Năng lượng đã ghi nhận',energy(summary['intake'].low,summary['intake'].high) if summary['food_logs'] else 'Chưa ghi')
b.metric('Thời gian vận động',f"{fmt(summary['activity_minutes'])} phút" if summary['activity_logs'] else 'Chưa ghi')
known=[r for r in summary['activity_logs'] if r['estimated_kcal'] is not None]
c.metric('Ước tính từ hoạt động đã ghi',f"{fmt(summary['activity_kcal_known'])} kcal" if known else 'Chưa ước tính')
if summary['activity_estimates_missing']: st.caption(f"{summary['activity_estimates_missing']} hoạt động chưa có dữ liệu năng lượng; mục trên chỉ cộng các ước tính đã biết.")

weekly=weekly_summary(cf,uid,day)
balance_status,trend_status=render_profile(st,cf,uid,day,local_at(day,entry_time),action,fmt,energy,weekly,summary,demo=not logged_in)

home,food,recipe,activity,inbox=st.tabs(['Tổng quan','Món ăn','Công thức','Vận động','Thông báo'])
with home:
    st.subheader('Nhật ký ăn uống')
    if not summary['food_logs']: st.info('Chưa có món ăn được ghi nhận cho ngày này.')
    for row in summary['food_logs']:
        left,right,delete=st.columns([5,2,1])
        left.write(f"**{row['name']}** · {stamp(row['eaten_at'])} · {MEAL_NAMES.get(row['meal'],row['meal'])}")
        left.caption(f"{fmt(row['quantity'])} {row['unit'] or 'phần'}")
        right.write(energy(row['kcal_min_snapshot'],row['kcal_max_snapshot']))
        if delete.button('Xóa',key=f"del_food_{row['log_id']}"):
            action(lambda:cf.delete_food_log(uid,row['log_id']),'Đã xóa mục nhật ký.')
    st.subheader('Nhật ký vận động')
    if not summary['activity_logs']: st.caption('Chưa ghi nhận hoạt động.')
    for row in summary['activity_logs']:
        left,right,delete=st.columns([5,2,1]); left.write(f"**{row['activity_vi']}** · {fmt(row['duration_minutes'])} phút")
        left.caption(stamp(row['performed_at'])+(f" · {fmt(row['distance_m'])} m" if row['distance_m'] is not None else ''))
        right.write(f"{fmt(row['estimated_kcal'])} kcal" if row['estimated_kcal'] is not None else 'Chưa ước tính')
        if delete.button('Xóa',key=f"del_activity_{row['activity_log_id']}"):
            action(lambda:cf.delete_activity_log(uid,row['activity_log_id']),'Đã xóa hoạt động.')
    with st.expander('Xu hướng 7 ngày',expanded=True):
        trend=pd.DataFrame(weekly).set_index('date')
        st.caption('Khoảng năng lượng từ nhật ký ăn uống (ngày thiếu dữ liệu để trống).')
        if trend[['intake_min','intake_max']].notna().any().any():
            st.line_chart(trend[['intake_min','intake_max']].rename(columns={'intake_min':'Ước tính thấp','intake_max':'Ước tính cao'}))
        else: st.caption('Chưa đủ nhật ký ăn uống để vẽ.')
        st.caption('Thời gian vận động đã ghi nhận (phút).')
        if trend['activity_minutes'].notna().any(): st.bar_chart(trend[['activity_minutes']].rename(columns={'activity_minutes':'Phút vận động'}))
        else: st.caption('Chưa có dữ liệu vận động.')

with food:
    st.subheader('Thêm món ăn')
    q=st.text_input('Tìm món ăn hoặc nguyên liệu',placeholder='Ví dụ: pho bo, cơm trắng, sushi')
    cuisine=st.selectbox('Nền ẩm thực',CUISINES)
    options=cf.search_foods(q,cuisine=None if cuisine=='Tất cả' else cuisine,limit=80)
    if not options: st.info('Không tìm thấy món phù hợp.')
    else:
        by_id={p['portion_id']:p for p in options}
        pid=st.selectbox('Món và khẩu phần tham chiếu',list(by_id),format_func=lambda x:portion_label(by_id[x]))
        p=by_id[pid]
        st.caption(f"Nguồn: {p['source_name']} · {p['notes']}")
        basis=st.radio('Cách nhập lượng ăn',['unit','grams'] if p['grams'] else ['unit'],format_func=lambda x:p['unit'] if x=='unit' else 'Theo gram',horizontal=True,key=f'food_basis_{pid}')
        amount=st.number_input('Số lượng',min_value=0.01,value=float(p['quantity'] if basis=='unit' else p['grams']),step=0.5,key=f'food_amount_{pid}_{basis}')
        e=cf.preview_food(pid,amount,basis)
        st.metric('Năng lượng ước tính',energy(e.low,e.high))
        meal=st.selectbox('Bữa ăn',list(MEALS),key='food_meal')
        if st.button('Thêm vào nhật ký',type='primary',key='add_food'):
            action(lambda:cf.log_food(uid,pid,amount,meal=MEALS[meal],eaten_at=local_at(day,entry_time),basis=basis),'Đã lưu món ăn.')

with recipe:
    st.subheader('Công thức tự nấu')
    recipes=cf.list_recipes(uid)
    if recipes:
        labels={r['recipe_id']:r['name'] for r in recipes}
        rid=st.selectbox('Công thức đã lưu',list(labels),format_func=labels.get)
        detail=cf.get_recipe(uid,rid)
        st.write(f"**Mỗi phần:** {energy(detail['per_serving'].low,detail['per_serving'].high)}")
        count=st.number_input('Số phần đã ăn',min_value=0.01,value=1.0,step=0.5,key='recipe_eaten')
        meal=st.selectbox('Bữa ăn',list(MEALS),key='recipe_meal')
        if st.button('Ghi công thức vào nhật ký',key='log_recipe'):
            action(lambda:cf.log_recipe(uid,rid,count,meal=MEALS[meal],eaten_at=local_at(day,entry_time)),'Đã lưu phần ăn từ công thức.')
    st.divider()
    st.markdown('#### Tạo công thức mới')
    recipe_name=st.text_input('Tên món tự nấu')
    servings=st.number_input('Tổng số phần của công thức',min_value=0.01,value=1.0,step=1.0)
    n=st.number_input('Số nguyên liệu',min_value=1,max_value=12,value=2,step=1)
    ingredients=[]; low=high=0.0
    for i in range(int(n)):
        st.markdown(f'**Nguyên liệu {i+1}**')
        q=st.text_input('Tìm nguyên liệu',key=f'ingredient_q_{i}',placeholder='Ví dụ: ức gà, nấm, dầu')
        options=cf.search_foods(q,food_type='ingredient',limit=50)+cf.search_foods(q,food_type='basic',limit=50)
        options={p['portion_id']:p for p in options}
        if not options:
            st.caption('Không tìm thấy nguyên liệu.'); continue
        pid=st.selectbox('Khẩu phần nguồn',list(options),format_func=lambda x:portion_label(options[x]),key=f'ingredient_p_{i}')
        p=options[pid]
        amount=st.number_input(f"Số lượng ({p['unit']})",value=float(p['quantity']),min_value=0.01,step=1.0,key=f'ingredient_amount_{i}_{pid}')
        e=cf.preview_food(pid,amount)
        low+=float(e.low); high+=float(e.high)
        st.caption(energy(e.low,e.high)); ingredients.append({'portion_id':pid,'amount':amount})
    st.write(f'**Toàn bộ công thức:** {energy(low,high)} · **Mỗi phần:** {energy(low/servings,high/servings)}')
    if st.button('Lưu công thức',type='primary',disabled=not recipe_name.strip() or len(ingredients)!=n):
        action(lambda:cf.create_recipe(uid,recipe_name,servings,ingredients),'Đã lưu công thức.')

with activity:
    st.subheader('Ghi hoạt động đã thực hiện')
    options={a['activity_code']:a for a in cf.list_activities()}
    if options:
        code=st.selectbox('Hoạt động',list(options),format_func=lambda x:options[x]['activity_vi'])
        st.caption('MET tham chiếu: '+str(options[code]['met']))
        minutes=st.number_input('Thời gian thực hiện (phút)',min_value=0.01,step=5.0,value=10.0)
        distance=st.number_input('Khoảng cách (m, tùy chọn)',min_value=0.0,value=None,step=100.0)
        weight=st.number_input('Cân nặng dùng để ước tính (kg, tùy chọn)',min_value=0.01,value=None,step=1.0)
        st.caption('Có thể bỏ trống cân nặng; thời lượng vẫn được ghi ngay cả khi không có ước tính năng lượng.')
        if st.button('Lưu hoạt động',type='primary'):
            action(lambda:cf.log_activity(uid,code,minutes,distance_m=distance,weight_kg=weight,performed_at=local_at(day,entry_time)),'Đã lưu hoạt động.')

with inbox:
    st.subheader('Thông báo nhật ký')
    render_energy_notices(st,balance_status,trend_status)
    for _,message in contextual_notices(summary): st.info(message)
    if st.button('Lưu thông báo cho ngày đã chọn'):
        action(lambda:notices.refresh(uid,day,summary),'Đã đồng bộ thông báo.')
    try: records=notices.list(uid)
    except Exception: st.warning('Chưa có migration thông báo v2.'); records=[]
    for notice in records:
        left,right=st.columns([5,1]); left.write(notice['message']); left.caption(notice['event_key'] or '')
        if notice['read_at'] is None:
            if right.button('Đã đọc',key=f"read_{notice['notification_id']}"):
                action(lambda:notices.mark_read(uid,notice['notification_id']),'Đã đánh dấu thông báo.')
        else: right.caption('Đã đọc')
    st.caption('Thông báo chỉ ở trong ứng dụng; không gửi email, push hoặc yêu cầu tập luyện để bù lượng ăn.')
