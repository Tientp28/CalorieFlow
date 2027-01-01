"""Optional adult energy estimates and observed weight trends (not dieting targets).
References: https://pubmed.ncbi.nlm.nih.gov/2305711/ ;
https://www.fao.org/4/Y5686e/y5686e07.htm. PAL ranges are approximations.
"""
from datetime import date, datetime, timedelta
from decimal import Decimal
from statistics import median
from zoneinfo import ZoneInfo
from backend import BackendError, EnergyRange, number, day_bounds, utc_time

PAL = {'light':(Decimal('1.40'),Decimal('1.69')),
       'moderate':(Decimal('1.70'),Decimal('1.99')),
       'active':(Decimal('2.00'),Decimal('2.40'))}
LEVELS={'light':'Chủ yếu ngồi / vận động nhẹ','moderate':'Vận động vừa thường ngày','active':'Công việc hoặc sinh hoạt rất năng động'}
TREND_LABELS={'insufficient':'Chưa đủ dữ liệu cân nặng','stable':'Xu hướng cân nặng ổn định',
              'decreasing':'Xu hướng cân nặng giảm','increasing':'Xu hướng cân nặng tăng'}

BALANCE_LABELS={
    'no_profile':'Chưa có ước tính nhu cầu năng lượng mỗi ngày',
    'no_intake':'Chưa có nhật ký ăn uống cho ngày đã chọn',
    'below':'Năng lượng đã ghi nhận thấp hơn khoảng nhu cầu tham khảo',
    'within':'Năng lượng đã ghi nhận nằm trong khoảng nhu cầu tham khảo',
    'above':'Năng lượng đã ghi nhận cao hơn khoảng nhu cầu tham khảo',
    'overlap':'Khoảng năng lượng đã ghi nhận giao với khoảng nhu cầu tham khảo',
}
BALANCE_NOTE=('So sánh nhật ký với nhu cầu ước tính cho cả ngày, không phải kết luận tăng/giảm cân. '
              'Nhật ký có thể chưa đầy đủ; không cần ăn ít hơn hoặc tập bù để đạt một con số.')
TREND_NOTE='Dựa trên số đo cân nặng thực tế, không dự báo từ calo trong ngày.'


def daily_energy_balance(intake, needs):
    """Compare estimated ranges, not a diet target or forecast. None means missing data."""
    if intake is None: return 'no_intake'
    if needs is None: return 'no_profile'
    if intake.high < needs.low: return 'below'
    if intake.low > needs.high: return 'above'
    if intake.low >= needs.low and intake.high <= needs.high: return 'within'
    return 'overlap'


def render_energy_notices(st, balance_status, trend_status):
    left,right=st.columns(2)
    with left:
        st.markdown('**Cân bằng năng lượng trong ngày**')
        st.info(BALANCE_LABELS[balance_status])
        st.caption(BALANCE_NOTE)
    with right:
        st.markdown('**Xu hướng cân nặng**')
        st.info(TREND_LABELS[trend_status])
        st.caption(TREND_NOTE)


def energy_estimate(age,height_cm,weight_kg,sex,level):
    """Approximate resting expenditure and habitual daily expenditure for adults.
    No calorie intake target, deficit, weight projection, or extra exercise amount.
    Based on Mifflin-St Jeor REE multiplied by a broad habitual PAL range.
    """
    if type(age) is not int or not 19<=age<=78 or sex not in ('male','female') or level not in PAL:
        raise BackendError('Không đủ dữ liệu phù hợp cho mô hình người trưởng thành')
    height=number(height_cm,'Chiều cao'); weight=number(weight_kg,'Cân nặng')
    if not (100<=height<=250 and 30<=weight<=300):
        raise BackendError('Thông tin nằm ngoài phạm vi kiểm tra đầu vào của ứng dụng')
    ree=Decimal(10)*weight+Decimal('6.25')*height-Decimal(5)*age+(Decimal(5) if sex=='male' else -Decimal(161))
    if ree<=0: raise BackendError('Không thể ước tính với thông tin này')
    low,high=PAL[level]
    return {'ree':ree, 'tdee':EnergyRange(ree*low,ree*high)}


def mean_recorded(rows):
    """Exclude unlogged days. Partial logs are not confirmed complete intake."""
    usable=[row for row in rows if row['intake_min'] is not None and row['intake_max'] is not None]
    if not usable: return None,0
    n=len(usable)
    return EnergyRange(sum(Decimal(str(r['intake_min'])) for r in usable)/n,
                       sum(Decimal(str(r['intake_max'])) for r in usable)/n),n


def weight_trend(points, end_day):
    """Compare medians of two adjacent seven-day periods, no forecast.
    Two different days in each period required; 0.5 kg or 0.5% tolerance is a UI
    heuristic, not a clinical assessment. Same-day duplicates use latest reading.
    """
    latest={}
    for d,w in points:
        if end_day-timedelta(days=13)<=d<=end_day:
            latest[d]=number(w,'Cân nặng')
    split=end_day-timedelta(days=6)
    before=[w for d,w in latest.items() if d<split]
    after=[w for d,w in latest.items() if d>=split]
    if len(before)<2 or len(after)<2: return 'insufficient'
    a,b=median(before),median(after)
    tolerance=max(Decimal('0.5'),a*Decimal('0.005'))
    return 'stable' if abs(b-a)<=tolerance else 'increasing' if b>a else 'decreasing'


class ProfileService:
    def __init__(self,service): self.service=service
    def ensure_demo_schema(self):
        # Call only for the isolated in-memory SQLite demo.
        with self.service.db.transaction() as tx:
            cols=tx.rows('PRAGMA table_info(user_profiles)')
            if not any(c['name']=='estimate_sex' for c in cols):
                tx.execute('ALTER TABLE user_profiles ADD COLUMN estimate_sex TEXT')
            tx.execute('CREATE INDEX IF NOT EXISTS idx_weight_logs_user_date ON weight_logs(user_id,recorded_at)')
    def get(self,user_id):
        with self.service.db.transaction() as tx:
            self.service._user(tx,user_id)
            rows=tx.rows('SELECT birth_year,height_cm,activity_level,estimate_sex FROM user_profiles WHERE user_id=:uid',uid=user_id)
            return rows[0] if rows else {}
    def save(self,user_id,birth_year,height_cm,sex,level,as_of):
        age=as_of.year-birth_year if type(birth_year) is int else -1
        if not 19<=age<=78 or sex not in ('male','female') or level not in PAL:
            raise BackendError('Mô hình tham khảo chỉ hỗ trợ độ tuổi 19–78 và hồ sơ hợp lệ')
        height=number(height_cm,'Chiều cao')
        with self.service.db.transaction() as tx:
            self.service._user(tx,user_id)
            tx.execute('INSERT INTO user_profiles (user_id,birth_year,height_cm,estimate_sex,activity_level) '
                       'VALUES (:uid,:year,:height,:sex,:level) ON CONFLICT (user_id) DO UPDATE SET '
                       'birth_year=excluded.birth_year,height_cm=excluded.height_cm,estimate_sex=excluded.estimate_sex,activity_level=excluded.activity_level',
                       uid=user_id,year=birth_year,height=height,sex=sex,level=level)
    def record_weight(self,user_id,weight,at):
        w=number(weight,'Cân nặng')
        with self.service.db.transaction() as tx:
            self.service._user(tx,user_id)
            tx.execute('INSERT INTO weight_logs (user_id,weight_kg,recorded_at) VALUES (:uid,:kg,:at)',uid=user_id,kg=w,at=utc_time(at))
    def weights(self,user_id,end_day,days=14):
        with self.service.db.transaction() as tx:
            user=self.service._user(tx,user_id); zone=ZoneInfo(user['timezone'])
            first,_=day_bounds(end_day-timedelta(days=days-1),user['timezone']); _,last=day_bounds(end_day,user['timezone'])
            rows=tx.rows('SELECT weight_log_id,recorded_at,weight_kg FROM weight_logs WHERE user_id=:uid '
                         'AND recorded_at>=:first AND recorded_at<:last ORDER BY recorded_at,weight_log_id',uid=user_id,first=first,last=last)
        for r in rows:
            at=r['recorded_at']; at=datetime.fromisoformat(at) if isinstance(at,str) else at
            r['day']=at.astimezone(zone).date()
        return rows
    def delete_weight(self,user_id,log_id):
        with self.service.db.transaction() as tx:
            return bool(tx.rows('DELETE FROM weight_logs WHERE user_id=:uid AND weight_log_id=:id RETURNING weight_log_id',uid=user_id,id=log_id))


def render_profile(st,service,uid,day,entry_at,action,fmt,energy,weekly,summary,*,demo):
    """Sidebar data + dashboard summary. Failure in optional module cannot hide diary."""
    profiles=ProfileService(service)
    if demo: profiles.ensure_demo_schema()
    try:
        profile=profiles.get(uid); rows=profiles.weights(uid,day,90)
    except Exception:
        st.warning('Chưa thể tải hồ sơ. Hãy kiểm tra migration_v3.sql nếu dùng Neon.')
        balance_status=daily_energy_balance(summary['intake'] if summary['food_logs'] else None,None)
        render_energy_notices(st,balance_status,'insufficient')
        return balance_status,'insufficient'
    with st.sidebar.expander('Hồ sơ & cân nặng',expanded=not bool(profile)):
        st.caption('Tùy chọn, chỉ dùng để ước tính và quan sát xu hướng.')
        eligible=st.checkbox('Dùng ước tính dành cho người trưởng thành khỏe mạnh (19–78 tuổi, không mang thai/cho con bú)',key='energy_eligible')
        if eligible:
            with st.form('energy_profile_form'):
                age=st.number_input('Tuổi hiện tại',min_value=19,max_value=78,value=int(day.year-profile['birth_year']) if profile.get('birth_year') and 19<=day.year-profile['birth_year']<=78 else None,step=1)
                height=st.number_input('Chiều cao (cm)',min_value=1.0,value=float(profile['height_cm']) if profile.get('height_cm') else None,step=1.0)
                sex=st.selectbox('Tham số giới tính của công thức',['male','female'],index=['male','female'].index(profile['estimate_sex']) if profile.get('estimate_sex') in ('male','female') else None,format_func=lambda x:{'male':'Nam','female':'Nữ'}[x])
                level=st.selectbox('Mức vận động thường ngày',list(LEVELS),index=list(LEVELS).index(profile['activity_level']) if profile.get('activity_level') in LEVELS else None,format_func=LEVELS.get)
                if st.form_submit_button('Lưu hồ sơ'):
                    if age is None or height is None or sex is None or level is None: st.warning('Vui lòng nhập đủ dữ liệu.')
                    else: action(lambda:profiles.save(uid,day.year-int(age),height,sex,level,day),'Đã lưu hồ sơ.')
        with st.form('weight_record_form'):
            kg=st.number_input('Cân nặng đã đo (kg)',min_value=0.01,value=None,step=0.1)
            if st.form_submit_button('Lưu cân nặng'):
                if kg is None: st.warning('Nhập cân nặng đã đo nếu muốn lưu.')
                else: action(lambda:profiles.record_weight(uid,kg,entry_at),'Đã lưu cân nặng.')
        if rows: st.caption(f"Lần ghi gần nhất: {fmt(rows[-1]['weight_kg'])} kg · {rows[-1]['day']:%d/%m/%Y}")
    est=None
    if eligible and profile and rows:
        try: est=energy_estimate(day.year-int(profile['birth_year']),profile['height_cm'],rows[-1]['weight_kg'],profile['estimate_sex'],profile['activity_level'])
        except (BackendError,TypeError,KeyError,ValueError): pass
    avg,n=mean_recorded(weekly)
    needs=EnergyRange(round(est['tdee'].low/100)*100,round(est['tdee'].high/100)*100) if est else None
    c1,c2=st.columns(2)
    c1.metric('Nhu cầu năng lượng mỗi ngày (ước tính)',energy(needs.low,needs.high) if needs else 'Chưa ước tính')
    c2.metric('Trung bình năng lượng đã ghi (7 ngày)',energy(avg.low,avg.high) if avg else 'Chưa ghi')
    if est: c1.caption(f"Năng lượng khi nghỉ ngơi ≈ {round(est['ree']/100)*100:,} kcal/ngày. Nhu cầu mỗi ngày đã bao gồm mức vận động thường ngày.")
    else: c1.caption('Tùy chọn: cập nhật hồ sơ và cân nặng thực tế ở thanh bên.')
    c2.caption(f'{n}/7 ngày có bản ghi; nhật ký một phần có thể thấp hơn thực tế.')
    status=weight_trend([(r['day'],r['weight_kg']) for r in rows],day)
    balance_status=daily_energy_balance(summary['intake'] if summary['food_logs'] else None,needs)
    render_energy_notices(st,balance_status,status)
    with st.expander('Lịch sử cân nặng (tùy chọn)'):
        st.caption('So sánh trung vị hai tuần; cần ít nhất 2 ngày có số đo trong mỗi tuần. Ngưỡng ổn định là quy ước hiển thị, không phải đánh giá y khoa.')
        if rows:
            st.dataframe([{'Ngày':str(r['day']),'Cân nặng (kg)':float(r['weight_kg'])} for r in rows],hide_index=True,use_container_width=True)
            last=rows[-1]
            if st.button('Xóa lần ghi gần nhất',key='delete_latest_weight'):
                action(lambda:profiles.delete_weight(uid,last['weight_log_id']),'Đã xóa lần ghi cân nặng gần nhất.')
    return balance_status,status
