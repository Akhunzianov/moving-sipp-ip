"""Plot the archived R=10 results, heuristic comparison and trip outcomes."""
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

HERE = Path(__file__).resolve().parent
OUT = HERE / 'figures'
OUT.mkdir(exist_ok=True)
DATA = json.loads((HERE.parent / 'results/full.json').read_text())
NAMES = {'empty_64_64': 'Поле', 'room-64-64-16': 'Комнаты',
         'warehouse-10-20-10-2-2': 'Склад', 'random128': 'Случайная', 'Sydney_2_256': 'Сидней'}
plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 18, 'mathtext.fontset': 'stix',
                     'axes.spines.top': False, 'axes.spines.right': False})


def save(fig, name):
    fig.savefig(OUT / (name + '.png'), dpi=180, facecolor='white')
    plt.close(fig)


ORANGE, PURPLE, BLUE = '#cf7219', '#8256ad', '#226bc1'


def columns(ax, labels, values, ymax, ticks, fmt, colors, size=17):
    ax.bar(labels, values, color=colors, width=.57)
    ax.set_axisbelow(True)
    ax.set_ylim(0, ymax)
    ax.set_yticks(ticks)
    ax.grid(axis='y', color='.89', lw=1)
    ax.tick_params(axis='x', length=0, pad=10, labelsize=size)
    ax.tick_params(axis='y', length=0, pad=7, labelsize=size-2)
    ax.spines['left'].set_visible(False)
    for i, value in enumerate(values):
        ax.text(i, value+.023*ymax, fmt(value).replace('.', ','), ha='center',
                va='bottom', fontsize=size+1, weight='medium')


def visibility():
    """Trip outcomes and query volume are different measurements."""
    keys = ('4', '10', '20', 'all')
    labels = ['4', '10', '20', 'Вся карта']
    fig, axes = plt.subplots(1, 2, figsize=(13.2, 4.65))
    fig.subplots_adjust(left=.07, bottom=.16, top=.82, right=.985, wspace=.29)
    for ax, field, title, ymax, ticks in [
        (axes[0], 'arrived', 'Прибытия из 450 поездок', 520, [0, 100, 200, 300, 400, 450]),
        (axes[1], 'queries', 'Запросы к планировщику', 54500, [0, 15000, 30000, 45000])
    ]:
        values = [DATA['radii'][r][field] for r in keys]
        columns(ax, labels, values, ymax, ticks, lambda x: f'{x:,}'.replace(',', ' '),
                ['#88accc', BLUE, '#88accc', '#88accc'], 16)
        ax.set_yticklabels([f'{v:,}'.replace(',', ' ') for v in ticks])
        ax.set_title(title, fontsize=18, pad=15)
    save(fig, 'arrivals')


def results():
    """All methods below share one ordered replay of each query sequence."""
    stats = json.loads((HERE.parent / 'results/four_way.json').read_text())
    ids = ['astar', 'static', 'combined', 'combined_cache']
    labels = ['A* по времени', 'SIPP-IP', 'Проверка плана', 'Проверка и кэш']
    colors = [ORANGE, PURPLE, BLUE, '#168783']
    values = [stats['seconds'][m] for m in ids]
    fig, ax = plt.subplots(figsize=(13, 4.6))
    fig.subplots_adjust(left=.065, bottom=.17, top=.94, right=.995)
    maximum = max(values)*1.23
    columns(ax, labels, values, maximum, range(0, int(maximum), 5),
            lambda v: f'{v:.2f} с', colors, 18)
    save(fig, 'time')

    # Positive percentages always mean less time than a fresh SIPP-IP search.
    gains = {k: 100*(1-t['combined']/t['static']) for k, t in stats['updates_by_map'].items()}
    keys = sorted(gains, key=gains.get, reverse=True)
    fig, ax = plt.subplots(figsize=(12.7, 4.1))
    fig.subplots_adjust(left=.065, bottom=.17, top=.97, right=.995)
    maximum = max(gains.values())*1.22
    columns(ax, [NAMES[k] for k in keys], [gains[k] for k in keys], maximum,
            range(0, int(maximum), 10), lambda v: f'{v:.1f}%', BLUE, 18)
    save(fig, 'savings')


def preparation():
    """Compare versions of the same four methods. The first call is included."""
    old = json.loads((HERE.parent / 'results/heuristic/before.json').read_text())
    new = json.loads((HERE.parent / 'results/four_way.json').read_text())
    labels = ['A* по времени', 'SIPP-IP', 'Проверка плана', 'Проверка и кэш']
    ids = ['astar', 'static', 'combined', 'combined_cache']
    x = np.arange(len(ids))
    fig, ax = plt.subplots(figsize=(12, 5.2))
    fig.subplots_adjust(left=.085, bottom=.15, top=.86, right=.985)
    ax.set_title('Время планирования на 21 303 запросах, с', fontsize=21, pad=18)
    ax.set_axisbelow(True)
    ax.grid(axis='y', color='.89', lw=1)
    ax.spines['left'].set_visible(False)
    ax.tick_params(length=0, pad=8, labelsize=14)
    for shift, stats, color, label in [
            (-.185, old, '#9aabba', 'До оптимизации эвристики'),
            (.185, new, BLUE, 'После оптимизации')]:
        values = [stats['seconds'][key] for key in ids]
        bars = ax.bar(x + shift, values, width=.35, label=label, color=color)
        ax.bar_label(bars, labels=[f'{v:.2f}'.replace('.', ',') for v in values],
                     fontsize=15, padding=4)
    ax.set_ylim(0, max(old['seconds'].values())*1.14)
    ax.set_xticks(x, labels)
    ax.legend(loc='upper right', frameon=False, fontsize=15)
    save(fig, 'heuristic')


def cache_cost():
    # Use the same CLI replay for both plots. The right pair is a subset.
    stats = json.loads((HERE.parent / 'results/four_way.json').read_text())
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.25), sharey=True)
    fig.subplots_adjust(left=.067, bottom=.16, top=.80, right=.995, wspace=.15)
    for ax, key, title in zip(axes, ('update_seconds', 'search_seconds'),
                              ('20 991 обновление прогноза', 'Из них 4 885 с новым поиском')):
        group = stats[key]
        values = [1000 * group[label] for label in ('combined', 'combined_cache')]
        columns(ax, ['Без кэша', 'С кэшем'], values, 825, range(0, 801, 200),
                lambda v: f'{v:.0f} мс', [BLUE, '#168783'], 18)
        ax.set_title(title, fontsize=19, pad=12)
    save(fig, 'cache_cost')


if __name__ == '__main__':
    results()
    cache_cost()
    preparation()
    visibility()
