"""Локальная панель мониторинга. Запуск через streamlit run app.py."""
import tempfile
import wave
from pathlib import Path

import pandas as pd
import streamlit as st

from research import research
from monitor import analyze, demo, load_model, report, scan

st.set_page_config(page_title="Голоса леса", page_icon="🌿", layout="wide")
model = st.cache_resource(load_model)
st.html("""<style>
.block-container {max-width:1180px;padding-top:4rem}
[data-testid="stMetric"] {background:white;border:1px solid #d5e5dd;
border-radius:16px;padding:14px 20px;border-top:4px solid #28856e}
[data-testid="stMetricValue"] {font-weight:650;letter-spacing:-1px}
[data-testid="stSidebar"] h2 {letter-spacing:-1px}
</style>""")


def add_session():
    """Одна запись представляет одну точку за день."""
    uploaded = st.file_uploader("Утренняя запись · WAV PCM16, моно, 16 кГц", type="wav")
    if uploaded is None:
        return
    st.audio(uploaded.getvalue(), format="audio/wav")
    with st.form("session"):
        left, right = st.columns(2)
        site = left.text_input("Точка наблюдения").strip()
        day = right.date_input("Дата записи")
        rain = left.number_input("Осадки за сеанс, мм", min_value=0.0)
        wind = right.number_input("Ветер, м/с", min_value=0.0)
        st.caption("Повторная обработка той же точки и даты заменит результат.")
        if not st.form_submit_button("Проанализировать", type="primary"):
            return
    if not site or site[0] in "=+-@":
        st.error("Укажите название точки, начинающееся с буквы или цифры.")
        return
    try:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "record.wav"
            path.write_bytes(uploaded.getvalue())
            with st.spinner("Обработка записи в YAMNet…"):
                # Отложенная загрузка позволяет проверить формат до скачивания весов.
                hits, total = scan(path, lambda block: model()(block))
    except (ValueError, wave.Error, EOFError) as error:
        st.error(f"Проверьте формат записи и вход модели. {error}")
        return
    except Exception as error:
        st.error(f"Не удалось выполнить анализ. Проверьте установку и доступ к модели. {error}")
        return
    if total == 0:
        st.warning("Нужно хотя бы 10 секунд аудио.")
        return
    st.session_state.records[site, day] = (site, day, hits, total, rain, wind)
    st.success(f"Птицы отмечены в {hits} из {total} интервалов.")


def dashboard(rows, simulated):
    alerts = [r for r in rows if r[-1] == "Проверить"]
    a, b, c = st.columns(3)
    a.metric("Точки", len({r[0] for r in rows}))
    b.metric("Минуты наблюдений", f"{sum(r[3] for r in rows) / 6:.1f}")
    c.metric("Сеансы для проверки", len(alerts))
    for site, day, _, _, _, _, rate, base, _ in alerts:
        st.warning(f"{site} · {day:%d.%m.%Y} · {rate:.1%} при медиане {base:.1%}. "
                   "Прослушайте запись и проверьте микрофон.")
    frame = pd.DataFrame(rows, columns=["Точка", "Дата", "С птицами", "Всего",
                                        "Осадки, мм", "Ветер, м/с", "Активность, %",
                                        "Медиана, %", "Статус"])
    for column in ("Активность, %", "Медиана, %"):
        frame[column] = (pd.to_numeric(frame[column]) * 100).round(1)
    frame["Дата"] = pd.to_datetime(frame["Дата"])
    st.subheader("Доля интервалов с голосами птиц, %")
    frame["Дата"] = frame["Дата"].dt.strftime("%Y-%m-%d")
    st.bar_chart(frame, x="Дата", y="Активность, %", color="Точка", stack=False, height=285)
    st.caption("Каждый интервал длится 10 секунд. Дни с помехами видны на графике "
               "и исключены из расчёта медианы. Спад не доказывает исчезновение птиц.")
    st.dataframe(frame, hide_index=True, use_container_width=True)
    with tempfile.TemporaryDirectory() as folder:
        out = Path(folder)
        report(rows, out, simulated)
        for col, name, label in zip(st.columns(3), ["daily.csv", "index.html", "alerts.txt"],
                                    ["Данные CSV", "Отчёт HTML", "Оповещения TXT"]):
            col.download_button(label, (out / name).read_bytes(), name)


st.sidebar.header("Голоса леса")
st.sidebar.caption("АКУСТИЧЕСКИЙ МОНИТОРИНГ")
page = st.sidebar.radio("Раздел", ["Демонстрация", "Мои записи", "Исследование"])
st.sidebar.divider()
st.sidebar.markdown("**Как читать отчёт**")
st.sidebar.caption("Активность показывает, в какой доле десятисекундных интервалов слышны птицы.")
st.sidebar.caption("При снижении вдвое относительно недельной медианы от 20% проверьте запись и микрофон.")
if "records" not in st.session_state:
    st.session_state.records = {}
if page == "Исследование":
    research()
elif page == "Демонстрация":
    st.title("Активность птиц")
    st.caption("1–9 мая 2026   /   Демонстрационные данные   /   Модель не запускается")
    dashboard(list(analyze(demo())), True)
else:
    st.title("Мои записи")
    st.caption("Результаты хранятся в текущем сеансе. Скачайте их до перезагрузки страницы.")
    add_session()
    if st.session_state.records:
        dashboard(list(analyze(sorted(st.session_state.records.values()))), False)
    else:
        st.info("Для сравнения нужно минимум пять подходящих дней за предыдущую неделю. "
                "Записывайте от пяти минут в одно и то же время.")
