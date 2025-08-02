import pandas as pd
import numpy as np
from datetime import datetime

# Загрузка данных
fin = pd.read_csv('financial_data.csv')
prolong = pd.read_csv('prolongations.csv')

# Подготовка данных о финансах (преобразование в long формат)
columns_to_melt = [col for col in fin.columns if '202' in col]  # Выбираем только колонки с датами
fin_unpivoted = fin.melt(
    id_vars=['id', 'Причина дубля', 'Account'],  
    value_vars=columns_to_melt,                  
    var_name='date',                             
    value_name='amount'                        
)

# Конвертация сумм в числовой формат
def convert_amount(val):
    if isinstance(val, str):
        if val in ['стоп', 'end', 'в ноль']:
            return val
        print(f"Converting amount: {val.replace(',', '.').replace('\xa0', '')}")
        return float(val.replace('\xa0', '').replace(',', '.'))
    return val

fin_unpivoted['amount'] = fin_unpivoted['amount'].apply(convert_amount)

# Преобразование дат
def convert_russian_month(date_str):
    ru_months = {
        'январь': '01', 'февраль': '02', 'март': '03', 'апрель': '04',
        'май': '05', 'июнь': '06', 'июль': '07', 'август': '08',
        'сентябрь': '09', 'октябрь': '10', 'ноябрь': '11', 'декабрь': '12'
    }
    month, year = date_str.lower().split()
    month_num = ru_months[month]
    return pd.to_datetime(f"{year}-{month_num}-01")

# Конвертируем даты
fin_unpivoted['date'] = fin_unpivoted['date'].apply(convert_russian_month)
prolong['month'] = prolong['month'].apply(convert_russian_month)

# Оставляем только проекты из prolongations
fin_unpivoted = fin_unpivoted[fin_unpivoted.id.isin(prolong.id)]

def has_stop_or_end_for_date(group, date):
    """Проверяет наличие стоп/end для конкретной даты"""
    return group[group['date'] == date]['amount'].isin(['стоп', 'end']).any()

def all_parts_zero(group, date):
    """Проверяет, все ли части оплаты 'в ноль' для даты"""
    date_data = group[group['date'] == date]
    return all(val == 'в ноль' for val in date_data['amount'])

def get_sum_for_date(group, date):
    """Получает сумму для даты, исключая специальные значения"""
    date_data = group[group['date'] == date]
    numeric_values = date_data[~date_data['amount'].isin(['стоп', 'end', 'в ноль'])]['amount']
    return numeric_values.sum() if not numeric_values.empty else 0

def calculate_coefficients(month_date):
    """
    Рассчитывает коэффициенты пролонгации для указанного месяца
    """
    # Получаем проекты, завершившиеся в предыдущем месяце
    month_projects = prolong[prolong['month'] == month_date]
    
    # Определяем даты для расчетов
    next_month = month_date + pd.DateOffset(months=1)
    second_month = month_date + pd.DateOffset(months=2)
    prev_month = month_date - pd.DateOffset(months=1)
    
    results = []
    
    # Для каждого менеджера
    for manager in prolong['AM'].unique():
        if manager == 'без А/М':
            continue
            
        # Получаем проекты менеджера
        manager_projects = month_projects[month_projects['AM'] == manager]
        
        manager_sum_current = 0
        manager_sum_next = 0
        manager_sum_second = 0
        
        # Для каждого проекта менеджера
        for project_id in manager_projects['id']:
            project_data = fin_unpivoted[fin_unpivoted['id'] == project_id]
            
            # Проверяем наличие стоп/end в текущем месяце
            if has_stop_or_end_for_date(project_data, month_date):
                continue
                
            # Получаем суммы за текущий месяц
            current_sum = get_sum_for_date(project_data, month_date)
            
            # Если все части "в ноль", берем предыдущий месяц
            if all_parts_zero(project_data, month_date):
                current_sum = get_sum_for_date(project_data, prev_month)
            
            # Получаем суммы за следующий месяц (если нет стоп/end)
            next_sum = 0
            if not has_stop_or_end_for_date(project_data, next_month):
                next_sum = get_sum_for_date(project_data, next_month)
            
            # Если нет данных за следующий месяц, проверяем второй месяц
            second_sum = 0
            if next_sum == 0 and not has_stop_or_end_for_date(project_data, second_month):
                second_sum = get_sum_for_date(project_data, second_month)
            
            manager_sum_current += current_sum
            manager_sum_next += next_sum
            manager_sum_second += second_sum
        
        # Расчет коэффициентов
        coef1 = manager_sum_next / manager_sum_current if manager_sum_current != 0 else 0
        coef2 = manager_sum_second / manager_sum_current if manager_sum_current != 0 and manager_sum_next == 0 else None
        
        results.append({
            'manager': manager,
            'month': month_date,
            'coef1': round(coef1, 2),
            'coef2': round(coef2, 2) if coef2 is not None else None,
            'sum_current': round(manager_sum_current, 2),
            'sum_next': round(manager_sum_next, 2),
            'sum_second': round(manager_sum_second, 2)
        })
    
    return pd.DataFrame(results)

# Расчет для всех месяцев 2023 года
all_results = pd.DataFrame()
year_2023 = prolong[prolong['month'].dt.year == 2023]['month'].unique()

for month in sorted(year_2023):
    monthly_results = calculate_coefficients(month)
    all_results = pd.concat([all_results, monthly_results])

# Сортировка результатов
all_results = all_results.sort_values(['manager', 'month'])

# Вывод результатов
print("\nКоэффициенты пролонгации по менеджерам и месяцам:")
print(all_results)

# Расчет средних коэффициентов по менеджерам за год
yearly_summary = all_results.groupby('manager').agg({
    'coef1': 'mean',
    'sum_current': 'sum',
    'sum_next': 'sum'
}).round(2)

print("\nСредние коэффициенты за год по менеджерам:")
print(yearly_summary)