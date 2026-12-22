"""Сводка решений YAMNet по сохранённым результатам ESC-50."""
from pathlib import Path

import pandas as pd
import streamlit as st

from evaluate import metrics


def research():
    st.title("Проверка YAMNet")
    st.caption("ESC-50   /   4 категории звуков   /   порог Bird ≥ 0,30")
    root = Path(__file__).parent / "evaluation"
    try:
        data = pd.concat([pd.read_csv(root / f"fold{i}.csv").assign(fold=i)
                          for i in range(1, 6)], ignore_index=True)
    except FileNotFoundError:
        st.error("Для сводки нужны файлы fold1.csv … fold5.csv из папки evaluation.")
        return
    choice = st.radio("Часть набора", ["Все", "1", "2", "3", "4", "5"],
                                  horizontal=True)
    if choice and choice != "Все":
        data = data[data.fold == int(choice)]
    result = metrics(data.to_dict("records"))
    tp, fp, fn, tn = (result[k] for k in ("tp", "fp", "fn", "tn"))
    scores = [(tp + tn) / len(data), result["precision"], result["recall"],
              2 * tp / (2 * tp + fp + fn)]
    for col, label, score in zip(st.columns(4), ["Accuracy", "Precision", "Recall", "F1"], scores):
        col.metric(label, "—" if score is None else f"{score:.2%}".replace(".", ","))
    st.subheader(f"Решения модели · {len(data)} записей")
    left, right = st.columns([3, 2])
    with left:
        st.table(pd.DataFrame({"Птицы отмечены": [tp, fp], "Не отмечены": [fn, tn]},
                              index=["Щебет птиц", "Другие звуки"]))
    with right:
        st.info(f"Найдено {tp} из {tp + fn} записей щебета. "
                f"Среди {tn + fp} других записей модель отметила птиц в {fp}.")
    errors = data[data.expected != data.detected].copy()
    if errors.empty:
        st.success("Все ответы совпали с разметкой этой части.")
    else:
        st.subheader("Расхождения с разметкой")
        errors["Основной звук"] = errors.category.map(
            {"chirping_birds": "Щебет", "wind": "Ветер", "rain": "Дождь", "dog": "Лай"})
        errors["Решение"] = errors.detected.map({True: "Птицы отмечены", False: "Пропуск"})
        st.dataframe(errors.rename(columns={"filename": "Файл", "fold": "Часть"})[
            ["Часть", "Файл", "Основной звук", "Решение"]], hide_index=True, use_container_width=True)
    st.caption("Пятисекундные записи дополнены тишиной до 10 секунд. Основная метка может "
               "не учитывать фоновых птиц. Для проверки тревог нужны многодневные наблюдения.")
    st.download_button("Скачать решения CSV", data.to_csv(index=False).encode("utf-8-sig"),
                       "predictions.csv")
