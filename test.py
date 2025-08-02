import pandas as pd
import numpy as np
from datetime import datetime

# Загрузка данных
financial_data = pd.read_csv('financial_data.csv', sep=',', decimal=',', thousands=' ')
prolongations = pd.read_csv('prolongations.csv')

# Преобразование названий месяцев в даты
month_map = {
    'январь': '01', 'февраль': '02', 'март': '03', 'апрель': '04',
    'май': '05', 'июнь': '06', 'июль': '07', 'август': '08',
    'сентябрь': '09', 'октябрь': '10', 'ноябрь': '11', 'декабрь': '12'
}

# Преобразование финансовых данных
def parse_month(month_str):
    parts = month_str.split()
    if len(parts) == 2:
        month, year = parts
        month_num = month_map.get(month.lower())
        return f"01.{month_num}.{year}"
    return None

# Применение функции ко всем колонкам (кроме служебных)
month_columns = [col for col in financial_data.columns if col not in ['id', 'Причина дубля', 'Account']]
for col in month_columns:
    financial_data[col] = financial_data[col].apply(
        lambda x: 0 if x in ['стоп', 'end', 'в ноль'] else float(str(x).replace(' ', '').replace(',', '.')) if isinstance(x, str) else x
    )

# Преобразование в длинный формат
financial_data_long = financial_data.melt(
    id_vars=['id', 'Причина дубля', 'Account'],
    value_vars=month_columns,
    var_name='month_name',
    value_name='amount'
)
financial_data_long['date'] = financial_data_long['month_name'].apply(parse_month)
financial_data_long['date'] = pd.to_datetime(financial_data_long['date'], format='%d.%m.%Y')

# Обработка пролонгаций
prolongations['date'] = prolongations['month'].apply(
    lambda x: pd.to_datetime(parse_month(x), format='%d.%m.%Y')
)

# Функция для определения последнего месяца реализации
def get_last_active_month(group):
    group = group.sort_values('date')
    non_zero = group[group['amount'] > 0]
    if non_zero.empty:
        return group.iloc[-1]['date'] if not group.empty else None
    return non_zero.iloc[-1]['date']

# Вычисление последнего месяца для каждого проекта
last_months = financial_data_long.groupby('id').apply(get_last_active_month).reset_index()
last_months.columns = ['id', 'last_month']

# Объединение данных
merged_data = pd.merge(
    financial_data_long,
    last_months,
    on='id',
    how='left'
)

# Функция для расчета сумм пролонгации
def calculate_prolongation_sums(row):
    project_id = row['id']
    last_month = row['last_month']
    manager = row['Account']
    
    # Получение данных по проекту
    project_data = financial_data_long[financial_data_long['id'] == project_id]
    project_data = project_data.sort_values('date')
    
    # Сумма в последнем месяце
    last_month_data = project_data[project_data['date'] == last_month]
    last_month_sum = last_month_data['amount'].sum()
    
    # Сумма в следующем месяце (M+1)
    next_month = last_month + pd.DateOffset(months=1)
    next_month_data = project_data[project_data['date'] == next_month]
    next_month_sum = next_month_data['amount'].sum()
    
    # Сумма во втором месяце (M+2)
    second_month = last_month + pd.DateOffset(months=2)
    second_month_data = project_data[project_data['date'] == second_month]
    second_month_sum = second_month_data['amount'].sum()
    
    return pd.Series([last_month_sum, next_month_sum, second_month_sum, manager])

# Применение функции
prolongation_sums = last_months.apply(calculate_prolongation_sums, axis=1)
prolongation_sums.columns = ['last_month_sum', 'next_month_sum', 'second_month_sum', 'manager']

# Расчет коэффициентов
prolongation_sums['coef1'] = np.where(
    prolongation_sums['last_month_sum'] > 0,
    prolongation_sums['next_month_sum'] / prolongation_sums['last_month_sum'],
    0
)
prolongation_sums['coef2'] = np.where(
    (prolongation_sums['last_month_sum'] > 0) & (prolongation_sums['next_month_sum'] == 0),
    prolongation_sums['second_month_sum'] / prolongation_sums['last_month_sum'],
    0
)

# Агрегация по менеджерам и месяцам
report = prolongation_sums.groupby(['manager', prolongation_sums.index.year]).agg({
    'coef1': 'mean',
    'coef2': 'mean',
    'last_month_sum': 'sum',
    'next_month_sum': 'sum',
    'second_month_sum': 'sum'
})

# Добавление общего по отделу
department_report = report.groupby('year').agg({
    'coef1': 'mean',
    'coef2': 'mean',
    'last_month_sum': 'sum',
    'next_month_sum': 'sum',
    'second_month_sum': 'sum'
})
department_report['manager'] = 'Все отдел'

# Объединение отчетов
final_report = pd.concat([report.reset_index(), department_report.reset_index()])

# Сохранение результатов
final_report.to_excel('prolongation_report.xlsx', index=False)