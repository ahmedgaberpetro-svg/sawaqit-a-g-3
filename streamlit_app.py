# -*- coding: utf-8 -*-
import streamlit as st, pandas as pd, io, time
from core import Inputs, distribute, tiers_from_p1

st.set_page_config(page_title="حساب استهلاكات السواقط", layout="wide")

# كروت F8/F9 جنب بعض
top1, top2 = st.columns(2)
with top1: st.markdown("<div style='background:#166534;color:#fff;padding:10px;border-radius:12px;text-align:center;font-weight:700'>الكمية المستهدفة (م³): <span id='qt'>—</span></div>", unsafe_allow_html=True)
with top2: st.markdown("<div style='background:#0f766e;color:#fff;padding:10px;border-radius:12px;text-align:center;font-weight:700'>القيمة المستهدفة (ج): <span id='vt'>—</span></div>", unsafe_allow_html=True)

# اعكس: المخرجات يسار، المعطيات يمين
col_out, col_in = st.columns([1.2, 1.2])

def nx(v, default=0.0):
    try:
        s = str(v).strip()
        if s == "": return default
        return float(s)
    except: return default

with col_in:
    st.markdown("### **المعطيات**")
    a1, a2 = st.columns(2)
    with a1:
        st.markdown("#### بداية الفترة")
        sdate = st.text_input("تاريخ قراءة بداية الفترة (YYYY/MM/DD)", value="")
        b2 = st.text_input("الاستهلاك الكلي (بداية)", value="")
        c2 = st.text_input("استهلاك الشهر السابق (بداية)", value="")
        d2 = st.text_input("الاستهلاك الحالي (بداية)", value="")
        e2 = st.text_input("الرصيد الحالي (بداية)", value="")
        c7 = st.text_input("قيمة الشحنة (الأولى)", value="")
        p1 = st.selectbox("سعر الشريحة (الأولى)", [2.35,2.50,2.60,3.00,4.00], index=1)
    with a2:
        st.markdown("#### نهاية الفترة")
        edate = st.text_input("تاريخ قراءة نهاية الفترة (YYYY/MM/DD)", value="")
        b3 = st.text_input("الاستهلاك الكلي (نهاية)", value="")
        c3 = st.text_input("استهلاك الشهر السابق (نهاية)", value="")
        d3 = st.text_input("الاستهلاك الحالي (نهاية)", value="")
        e3 = st.text_input("الرصيد الحالي (نهاية)", value="")
        c8 = st.text_input("قيمة الشحنة (الثانية)", value="")
        p2_calc, p3_calc = tiers_from_p1(p1)
        st.caption(f"سعر الشريحة الثانية: {p2_calc:.2f} — سعر الشريحة الثالثة: {p3_calc:.2f}")

    r1, r2, r3 = st.columns([1,1,1])
    with r1:
        monthly_fee = st.selectbox("الرسوم الشهرية", [6.20,7.10,12.0,13.68,17.5,19.5,0.0,"حر"], index=0)
    with r2:
        st.text_input("دمغة الاستهلاك", value="0.036", disabled=True)
        stamp = 0.036
    with r3:
        zero_tail = st.text_input("عدد الشهور بدون استهلاك", value="0")

    st.markdown("""
        <style>
            .calc-btn {background: linear-gradient(90deg,#0ea5a8,#10b981); color:#fff; padding:12px; border-radius:14px; text-align:center; font-weight:700; box-shadow:0 6px 18px rgba(16,185,129,.35);}
            .calc-btn:hover {opacity:.95}
        </style>
    """, unsafe_allow_html=True)
    go = st.button("احسب", help="يعيد التوزيع كل مرة عشوائيًا مع الحفاظ على التطابق.")

with col_out:
    st.markdown("### **المخرجات**")
    table_placeholder = st.empty()
    downloads = st.container()
    checks_exp = st.expander("نتائج التحقق (اختياري)", expanded=False)

if go:
    if monthly_fee == "حر":
        monthly_fee_val = nx(st.session_state.get("monthly_fee_custom","0"))
    else:
        monthly_fee_val = float(monthly_fee)

    # seed يتغير كل مرة ليوفّر توزيع مختلف مع كل ضغط
    seed = time.time()

    inp = Inputs(
        start_date=pd.to_datetime(sdate if sdate else "2000/01/01"),
        end_date=pd.to_datetime(edate if edate else "2000/02/01"),
        B2_STOT=nx(b2), C2_SPREV=nx(c2), D2_SCUR=nx(d2), E2_START_BAL=nx(e2),
        B3_ETOT=nx(b3), C3_EPREV=nx(c3), D3_ECUR=nx(d3), E3_END_BAL=nx(e3),
        topup1_net=nx(c7), topup2_net=nx(c8),
        p1=p1, p2=0.0, p3=0.0, stamp=stamp, monthly_fee=monthly_fee_val, zero_tail=int(nx(zero_tail,0))
    )
    res = distribute(inp, seed=seed)

    # حدّث الكروت أعلى الصفحة
    st.markdown(f"<script>document.getElementById('qt').innerText='{res.q_target:.1f}';</script>", unsafe_allow_html=True)
    st.markdown(f"<script>document.getElementById('vt').innerText='{res.v_target:.3f}';</script>", unsafe_allow_html=True)

    df = res.df.copy()

    # أضف صف المجموع بشكل واضح
    sum_row = {
        "مسلسل":"", "الشهر":"المجموع",
        "(م3) الكمية": round(df["(م3) الكمية"].sum(),1),
        "(ج) قيمة+دمغة بدون رسوم": round(df["(ج) قيمة+دمغة بدون رسوم"].sum(),3),
        "(ج) الرسوم الشهرية": round(df["(ج) الرسوم الشهرية"].sum(),3),
        "(ج) القيمة النهائية": round(df["(ج) القيمة النهائية"].sum(),3),
    }
    df_total = pd.concat([df, pd.DataFrame([sum_row])], ignore_index=True)

    # HTML مع تنسيق للصف الأخير + محاذاة وسط
    def df_to_html_centered(df_in: pd.DataFrame) -> str:
        styles = """
        <style>
        table.sq {width:100%; border-collapse:collapse; font-size:14px;}
        table.sq th, table.sq td {border:1px solid #e5e7eb; padding:6px 8px; text-align:center; vertical-align:middle;}
        table.sq th {background:#f1f5f9;}
        table.sq tr.total-row td {background:#FFD580; color:#b91c1c; font-weight:800;}
        </style>
        """
        html = ["<table class='sq'>"]
        # header
        html.append("<tr>"+ "".join(f"<th>{c}</th>" for c in df_in.columns) + "</tr>")
        # rows
        for i, row in df_in.iterrows():
            cls = " class='total-row'" if (i == len(df_in)-1) else ""
            html.append("<tr"+cls+">"+"".join(f"<td>{row[c]}</td>" for c in df_in.columns)+"</tr>")
        html.append("</table>")
        return styles + "".join(html)

    table_placeholder.markdown(df_to_html_centered(df_total), unsafe_allow_html=True)

    # تنزيل Excel/CSV/PDF in-memory
    with downloads:
        xlsx_buf = io.BytesIO()
        with pd.ExcelWriter(xlsx_buf, engine="openpyxl") as w:
            df_total.to_excel(w, index=False, sheet_name="النتيجة")
        xlsx_buf.seek(0)

        csv_buf = io.StringIO()
        df_total.to_csv(csv_buf, index=False)
        csv_bytes = csv_buf.getvalue().encode("utf-8")

        # PDF بسيط
        from reportlab.lib.pagesizes import A4
        from reportlab.pdfgen import canvas
        from reportlab.lib.units import cm
        from reportlab.lib import colors
        pdf_buf = io.BytesIO()
        c = canvas.Canvas(pdf_buf, pagesize=A4)
        width, height = A4
        c.setFont("Helvetica-Bold", 14)
        c.drawString(2*cm, height-2*cm, "حساب استهلاكات السواقط - تقرير")
        c.setFont("Helvetica", 10)
        y = height-3*cm
        cols = list(df_total.columns)
        col_w = (width-4*cm)/len(cols)
        # header
        c.setFillColor(colors.lightgrey); c.rect(2*cm, y, col_w*len(cols), 0.6*cm, fill=1, stroke=0)
        c.setFillColor(colors.black)
        for i,col in enumerate(cols):
            c.drawString(2*cm + i*col_w + 2, y+0.2*cm, str(col))
        y -= 0.7*cm
        # rows
        for ri, row in df_total.iterrows():
            if y < 2*cm:
                c.showPage(); y = height-2*cm
            if ri == len(df_total)-1:
                c.setFillColor(colors.orange)
                c.rect(2*cm, y, col_w*len(cols), 0.6*cm, fill=1, stroke=0)
                c.setFillColor(colors.red)
                c.setFont("Helvetica-Bold", 10)
            else:
                c.setFillColor(colors.black)
                c.setFont("Helvetica", 10)
            for i,col in enumerate(cols):
                c.drawString(2*cm + i*col_w + 2, y+0.2*cm, str(row[col]))
            y -= 0.7*cm
        c.save()
        pdf_buf.seek(0)

        st.download_button("تحميل النتيجة (Excel)", data=xlsx_buf, file_name="sawaqat_result.xlsx")
        st.download_button("تحميل النتيجة (CSV)", data=csv_bytes, file_name="sawaqat_result.csv")
        st.download_button("تحميل النتيجة (PDF)", data=pdf_buf, file_name="sawaqat_result.pdf")

    with checks_exp:
        st.json({
            "مجموع الكميات": float(res.df["(م3) الكمية"].sum()),
            "مجموع قيمة بدون رسوم": float(res.df["(ج) قيمة+دمغة بدون رسوم"].sum()),
            "مجموع الرسوم الشهرية": float(res.df["(ج) الرسوم الشهرية"].sum()),
            "مجموع القيم النهائية": float(res.df["(ج) القيمة النهائية"].sum()),
            "تطابق الكمية": f"{res.sums['q_sum']} == {res.sums['q_target']}",
            "تطابق القيمة (نهائي)": f"{res.sums['v_sum']} == {res.sums['v_target']}",
        })
