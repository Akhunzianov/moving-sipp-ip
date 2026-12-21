"""Rebuild the benchmark figures. Run from the repository root."""
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator, FuncFormatter

HERE = Path(__file__).resolve().parent
BLUE, ORANGE = '#2366A8', '#CE671D'
LABELS = ('4', '10', '20', '40', 'Вся карта')
RADII = ('4', '10', '20', '40', 'all')
plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 17,
                     'axes.spines.top': False, 'axes.spines.right': False,
                     'axes.spines.left': False, 'axes.spines.bottom': False})


def format_number(value, decimals=1):
    return f'{value:,.{decimals}f}'.replace(',', ' ').replace('.', ',').replace('-', '−')


def bars(ax, series, decimals, unit='', small=False):
    """Show savings on a zero baseline. A negative bar means extra work."""
    grouped = len(series) > 1
    width = .34 if grouped else .55
    values = [value for _, group, _ in series for value in group]
    low, high = min(0, min(values)), max(0, max(values))
    span = high - low or 1
    for j, (name, group, color) in enumerate(series):
        centers = [i + (j - (len(series) - 1)/2) * (width + .03) for i in range(len(group))]
        ax.bar(centers, group, width, color=color, label=name)
        for x, y in zip(centers, group):
            positive = y >= 0
            ax.annotate(format_number(y, decimals) + unit, (x, y),
                        xytext=(0, 5 if positive else -5), textcoords='offset points',
                        ha='center', va='bottom' if positive else 'top', color='#171B20',
                        weight='bold', fontsize=16 if grouped or small else 19)
    ax.set_ylim(low - (.16 if low < 0 else 0)*span, high + .18*span)
    ax.set_xticks(range(len(LABELS)), LABELS, fontsize=16 if small else 19)
    ax.set_xlim(-.55, len(LABELS) - .42)
    ax.tick_params(length=0, pad=8)
    ax.axhline(0, lw=1.1, color='#606971')
    if small:
        ax.set_yticks([])
    else:
        ax.yaxis.set_major_locator(MaxNLocator(nbins=5, integer=True))
        ax.yaxis.set_major_formatter(FuncFormatter(lambda x, _: format_number(x, 0) + unit))
        ax.set_axisbelow(True)
        ax.yaxis.grid(color='#DDE1E5', linewidth=.9)
    if grouped:
        ax.legend(loc='lower center', bbox_to_anchor=(.5, 1), frameon=False, fontsize=19,
                  ncol=2, handlelength=1, columnspacing=2, borderaxespad=0)


def save(fig, name):
    fig.savefig(HERE / 'figures' / f'radius_{name}.png', dpi=170, facecolor='white')
    plt.close(fig)


def plot(report):
    rows = [report[r]['all_scenarios'] for r in RADII]
    fig, axes = plt.subplots(1, 2, figsize=(13, 3.9))
    fig.subplots_adjust(left=.01, right=.985, bottom=.16, top=.80, wspace=.13)
    for ax, title, values, color in zip(axes, ['Доехали до цели из 450', 'Обновлений за 450 поездок'],
                                       [[d['outcomes']['arrived'] for d in rows],
                                        [d['update_count'] for d in rows]], [BLUE, ORANGE]):
        bars(ax, [(None, values, color)], 0, small=True)
        ax.set_title(title, fontsize=19, pad=12)
    save(fig, 'workload')

    # All ratios use time totals, not the average of individual speedups.
    def saved(method):
        return [d['all']['saved_pct'][method] for d in rows]

    def chart(name, series, unit='%'):
        fig, ax = plt.subplots(figsize=(12.8, 4.45))
        fig.subplots_adjust(left=.082, right=.985, top=.84 if len(series) > 1 else .98, bottom=.155)
        bars(ax, series, 1, unit)
        if name == 'intervals':
            sizes = [report[r]['astar_complete']['sequences'] for r in RADII]
            ax.set_xticks(range(len(LABELS)), [f'{r} ({n})' for r, n in zip(LABELS, sizes)], fontsize=16)
        if name in ('cache', 'both'):
            ax.set_ylim(common_limits)
        save(fig, name)

    if all('astar_complete' in report[r] for r in RADII):
        times = [report[r]['astar_complete']['all']['seconds'] for r in RADII]
        saving = [100 * (1 - t['static'] / t['astar']) for t in times]
        chart('intervals', [(None, saving, BLUE)])
    # Keep both incremental search plots on the same vertical scale.
    savings = saved('both') + saved('check_only') + saved('cache_only')
    low, high = min(0, min(savings)), max(0, max(savings))
    common_limits = (low * 1.2, high * 1.2)
    chart('cache', [(None, saved('cache_only'), ORANGE)])
    chart('both', [('Только проверка', saved('check_only'), BLUE),
                   ('Проверка и кэш', saved('both'), ORANGE)])
    chart('updates', [('Только кэш', [d['updates']['saved_pct']['cache_only'] for d in rows], BLUE),
                      ('Проверка и кэш', [d['updates']['saved_pct']['both'] for d in rows], ORANGE)])


if __name__ == '__main__':
    plot(json.loads((HERE.parent / 'results/radius_study.json').read_text()))
