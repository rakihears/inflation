"""
charts.py  –  Matplotlib drawing logic + hover tooltips for Inflation & FX dashboard.
"""
import matplotlib
matplotlib.use('TkAgg')
import matplotlib.pyplot as plt
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.patches import Patch

# ── Shared plot style ─────────────────────────────────────────────────────────
plt.rcParams.update({
    'font.family'     : 'DejaVu Sans',
    'axes.facecolor'  : '#ffffff',
    'figure.facecolor': '#f8fafc',
    'axes.edgecolor'  : '#cbd5e1',
    'axes.labelcolor' : '#1e293b',
    'xtick.color'     : '#475569',
    'ytick.color'     : '#475569',
    'xtick.labelsize' : 7,
    'ytick.labelsize' : 8,
    'axes.titlesize'  : 11,
    'axes.titleweight': 'bold',
    'axes.titlecolor' : '#1e293b',
    'grid.color'      : '#e2e8f0',
    'grid.alpha'      : 0.6,
    'axes.grid'       : True,
    'axes.axisbelow'  : True,
})

C_RED    = '#dc2626'
C_GREEN  = '#16a34a'
C_ORANGE = '#ea580c'
C_YELLOW = '#ca8a04'
C_BLUE   = '#2563eb'
C_GREY   = '#94a3b8'

# ── Track hover connection IDs so we can disconnect on chart refresh ──────────
_hover_cids = {}   # id(canvas) → list[cid]

def _clear_hover(canvas):
    for cid in _hover_cids.pop(id(canvas), []):
        canvas.mpl_disconnect(cid)

def _register_cid(canvas, cid):
    _hover_cids.setdefault(id(canvas), []).append(cid)


# ── Annotation factory ────────────────────────────────────────────────────────
def _make_annot(ax):
    return ax.annotate(
        '', xy=(0, 0), xytext=(0, 0),
        textcoords='offset points',
        bbox=dict(boxstyle='round,pad=0.7', fc='#0f172a',
                  ec='#334155', alpha=0.93, lw=0.8),
        fontsize=8.5, color='#f1f5f9',
        zorder=20, multialignment='left',
        annotation_clip=False,
    )


# ── Hover connector ───────────────────────────────────────────────────────────
def _connect_bar_hover(canvas, ax, bar_container, data_by_year, tooltip_fn):
    """
    Attach motion-hover tooltip to a bar chart.
    - bar_container : BarContainer returned by ax.bar()
    - data_by_year  : dict { year(int) : any }
    - tooltip_fn    : fn(year, data) -> str
    """
    annot = _make_annot(ax)
    annot.set_visible(False)
    rects = list(bar_container)

    def on_move(event):
        if event.inaxes != ax:
            if annot.get_visible():
                annot.set_visible(False)
                canvas.draw_idle()
            return

        hit = False
        for rect in rects:
            if rect.contains(event)[0]:
                xc    = rect.get_x() + rect.get_width() / 2
                yval  = rect.get_height()
                year  = int(round(xc))
                d     = data_by_year.get(year)
                if d is not None:
                    # Smart offset: stay inside axes
                    xlim  = ax.get_xlim()
                    mid_x = (xlim[0] + xlim[1]) / 2
                    ox    = -140 if xc > mid_x else 12
                    oy    = 12   if yval >= 0   else -90
                    annot.xyann = (ox, oy)
                    annot.xy    = (xc, yval)
                    annot.set_text(tooltip_fn(year, d))
                    annot.set_visible(True)
                    canvas.draw_idle()
                    hit = True
                break

        if not hit and annot.get_visible():
            annot.set_visible(False)
            canvas.draw_idle()

    cid = canvas.mpl_connect('motion_notify_event', on_move)
    _register_cid(canvas, cid)


# ── Tooltip text builders ─────────────────────────────────────────────────────
def _infl_tooltip(infl_data, avg):
    def fn(year, rate):
        if rate < 0:      cat, cat_col = 'Deflation', '🟢'
        elif rate < 4:    cat, cat_col = 'Low (0–4%)', '🟩'
        elif rate < 7:    cat, cat_col = 'Moderate (4–7%)', '🟡'
        elif rate < 10:   cat, cat_col = 'High (7–10%)', '🟠'
        else:             cat, cat_col = 'Very High (>10%)', '🔴'

        vs_avg   = round(rate - avg, 2)
        sign     = '+' if vs_avg >= 0 else ''

        # Find adjacent years
        years_sorted = sorted(infl_data.keys())
        idx   = years_sorted.index(year) if year in years_sorted else -1
        prev_r = infl_data.get(years_sorted[idx-1]) if idx > 0 else None
        next_r = infl_data.get(years_sorted[idx+1]) if 0 <= idx < len(years_sorted)-1 else None
        prev_yr = years_sorted[idx-1] if idx > 0 else None
        next_yr = years_sorted[idx+1] if 0 <= idx < len(years_sorted)-1 else None

        lines = [
            f"Year       : {year}",
            f"Inflation  : {rate:.2f}%",
            f"Category   : {cat}",
            f"vs Average : {sign}{vs_avg:.2f} pp  (avg {avg:.2f}%)",
        ]
        if prev_r is not None:
            chg = round(rate - prev_r, 2)
            lines.append(f"vs {prev_yr}  : {chg:+.2f} pp  ({prev_r:.2f}% → {rate:.2f}%)")
        if next_r is not None:
            lines.append(f"Next ({next_yr}): {next_r:.2f}%")
        return '\n'.join(lines)
    return fn


def _fx_rate_tooltip(fx_data, avg_rate):
    def fn(year, entry):
        rate     = entry.get('Rate', 0)
        prev_r   = entry.get('PrevRate')
        chg_inr  = entry.get('ChangeINR')
        chg_pct  = entry.get('ChangePercent')
        trend    = (entry.get('Trend') or 'baseline').capitalize()
        vs_avg   = round(rate - avg_rate, 2)
        arrow    = '↑ Appreciation' if (chg_pct or 0) < 0 else ('↓ Depreciation' if (chg_pct or 0) > 0 else '→ Stable')

        lines = [
            f"Year         : {year}",
            f"Rate         : 1 USD = INR {rate:.2f}",
            f"vs Avg (INR {avg_rate:.2f}): {vs_avg:+.2f}",
        ]
        if prev_r is not None:
            lines.append(f"Prev Year    : INR {prev_r:.2f}  ({year-1})")
        if chg_inr is not None:
            lines.append(f"INR Change   : {chg_inr:+.2f} per USD")
        if chg_pct is not None:
            lines.append(f"YoY Change   : {chg_pct:+.2f}%")
        lines.append(f"Trend        : {arrow}")

        # Cumulative from first available year
        years_sorted = sorted(fx_data.keys())
        first_yr  = years_sorted[0]
        first_rate = fx_data[first_yr]['Rate']
        cumul = round((rate - first_rate) / first_rate * 100, 2)
        lines.append(f"Since {first_yr}    : {cumul:+.2f}%")
        return '\n'.join(lines)
    return fn


def _fx_chg_tooltip(fx_data, avg_chg):
    def fn(year, entry):
        chg_pct  = entry.get('ChangePercent') or 0
        rate     = entry.get('Rate', 0)
        prev_r   = entry.get('PrevRate')
        chg_inr  = entry.get('ChangeINR')
        trend    = (entry.get('Trend') or 'baseline').capitalize()
        vs_avg   = round(chg_pct - avg_chg, 2)
        arrow    = '↑ Appreciation' if chg_pct < 0 else ('↓ Depreciation' if chg_pct > 0 else '→ Stable')

        lines = [
            f"Year         : {year}",
            f"YoY Change   : {chg_pct:+.2f}%",
            f"Trend        : {arrow}",
            f"vs Avg ({avg_chg:.2f}%): {vs_avg:+.2f} pp",
            f"Rate ({year})   : INR {rate:.2f} / USD",
        ]
        if prev_r is not None:
            lines.append(f"Rate ({year-1})   : INR {prev_r:.2f} / USD")
        if chg_inr is not None:
            lines.append(f"INR Shift    : {chg_inr:+.2f} per USD")
        return '\n'.join(lines)
    return fn


# ── Color helpers ─────────────────────────────────────────────────────────────
def _bar_color_inflation(rate):
    if rate < 0:   return C_GREEN
    if rate < 4:   return '#86efac'
    if rate < 7:   return C_YELLOW
    if rate < 10:  return C_ORANGE
    return C_RED

def _bar_color_change(pct):
    return C_RED if pct > 0 else C_GREEN


# ── Public: embed canvas ──────────────────────────────────────────────────────
def make_canvas(parent, fig):
    canvas = FigureCanvasTkAgg(fig, master=parent)
    canvas.get_tk_widget().pack(fill='both', expand=True)
    return canvas


# ── Public: draw inflation chart ──────────────────────────────────────────────
def draw_inflation(ax, fig, canvas, infl_data, yr_from, yr_to):
    """Draw color-coded inflation bar chart with hover tooltips."""
    _clear_hover(canvas)

    years = [y for y in sorted(infl_data) if yr_from <= y <= yr_to]
    rates = [infl_data[y] for y in years]
    if not years:
        return None

    ax.clear()
    colors = [_bar_color_inflation(r) for r in rates]
    bars   = ax.bar(years, rates, color=colors, width=0.75,
                    zorder=2, edgecolor='white', linewidth=0.4)

    avg = sum(rates) / len(rates)
    ax.axhline(avg, color=C_BLUE, linewidth=1.6, linestyle='--', zorder=3)
    ax.axhline(0,   color='#475569', linewidth=0.8, zorder=3)
    ax.text(years[-1] + 0.5, avg, f' Avg {avg:.2f}%',
            va='center', fontsize=7.5, color=C_BLUE, fontweight='bold')

    # Value labels on extreme bars only
    threshold = max(abs(r) for r in rates) * 0.75
    for bar, yr, rate in zip(bars, years, rates):
        if abs(rate) >= threshold:
            ax.text(bar.get_x() + bar.get_width() / 2,
                    rate + (0.3 if rate >= 0 else -0.7),
                    f'{rate:.1f}%', ha='center', va='bottom',
                    fontsize=6.5, color='#1e293b', fontweight='bold')

    ax.set_title(f'India CPI Inflation Rate  ({yr_from}–{yr_to})')
    ax.set_xlabel('Year')
    ax.set_ylabel('Inflation Rate (%)')
    ax.set_xlim(years[0] - 1, years[-1] + 1)

    ax.legend(handles=[
        Patch(facecolor=C_GREEN,   label='Deflation (<0%)'),
        Patch(facecolor='#86efac', label='Low (0–4%)'),
        Patch(facecolor=C_YELLOW,  label='Moderate (4–7%)'),
        Patch(facecolor=C_ORANGE,  label='High (7–10%)'),
        Patch(facecolor=C_RED,     label='Very High (>10%)'),
    ], fontsize=7, loc='upper left', framealpha=0.9, ncol=2)

    fig.tight_layout()

    # Hover data: { year: rate }
    data_by_year = {y: r for y, r in zip(years, rates)}
    _connect_bar_hover(canvas, ax, bars, data_by_year,
                       _infl_tooltip(infl_data, avg))

    return round(avg, 2)


# ── Public: draw USD/INR dual-panel chart ─────────────────────────────────────
def draw_fx(ax_top, ax_bot, fig, canvas, fx_data, yr_from, yr_to):
    """Draw absolute rate + YoY change panels with hover tooltips."""
    _clear_hover(canvas)

    years   = [y for y in sorted(fx_data) if yr_from <= y <= yr_to]
    rates   = [fx_data[y]['Rate'] for y in years]
    changes = [fx_data[y].get('ChangePercent') or 0 for y in years]
    if not years:
        return None, None

    # ── Top: absolute rate ────────────────────────────────────────────────────
    ax_top.clear()
    bars_top = ax_top.bar(years, rates, color=C_BLUE, width=0.75,
                          alpha=0.85, zorder=2, edgecolor='white', linewidth=0.4)
    avg_rate = sum(rates) / len(rates)
    ax_top.axhline(avg_rate, color=C_ORANGE, linewidth=1.6, linestyle='--', zorder=3)
    ax_top.text(years[-1] + 0.5, avg_rate, f' Avg {avg_rate:.2f}',
                va='center', fontsize=7.5, color=C_ORANGE, fontweight='bold')

    # Value labels every 5 bars
    for i, (yr, rate) in enumerate(zip(years, rates)):
        if i % 5 == 0 or yr in (years[0], years[-1]):
            ax_top.text(yr, rate + avg_rate * 0.012, f'{rate:.0f}',
                        ha='center', va='bottom', fontsize=6.5, color='#1e293b')

    ax_top.set_title(f'USD/INR Exchange Rate  ({yr_from}–{yr_to})')
    ax_top.set_ylabel('INR per 1 USD')
    ax_top.set_xlim(years[0] - 1, years[-1] + 1)
    ax_top.legend(handles=[
        Patch(facecolor=C_BLUE, alpha=0.85, label='INR/USD Rate'),
        plt.Line2D([0],[0], color=C_ORANGE, linestyle='--',
                   label=f'Average  INR {avg_rate:.2f}'),
    ], fontsize=7.5, loc='upper left')

    # ── Bottom: YoY % change ──────────────────────────────────────────────────
    ax_bot.clear()
    colors   = [_bar_color_change(c) for c in changes]
    bars_bot = ax_bot.bar(years, changes, color=colors, width=0.75,
                          zorder=2, edgecolor='white', linewidth=0.4)
    avg_chg  = sum(changes) / len(changes)
    ax_bot.axhline(avg_chg, color=C_BLUE, linewidth=1.5, linestyle='--', zorder=3)
    ax_bot.axhline(0,       color='#475569', linewidth=0.8, zorder=3)
    ax_bot.text(years[-1] + 0.5, avg_chg, f' Avg {avg_chg:.2f}%',
                va='center', fontsize=7.5, color=C_BLUE, fontweight='bold')

    ax_bot.set_title('YoY Change in INR vs USD')
    ax_bot.set_ylabel('Change (%)')
    ax_bot.set_xlabel('Year')
    ax_bot.set_xlim(years[0] - 1, years[-1] + 1)
    ax_bot.legend(handles=[
        Patch(facecolor=C_RED,   label='Depreciation (INR weakened)'),
        Patch(facecolor=C_GREEN, label='Appreciation (INR strengthened)'),
        plt.Line2D([0],[0], color=C_BLUE, linestyle='--',
                   label=f'Average  {avg_chg:.2f}%'),
    ], fontsize=7, loc='upper left', framealpha=0.9)

    fig.tight_layout()
    fig.subplots_adjust(hspace=0.55)

    # Hover data: { year: entry_dict }
    data_by_year = {y: fx_data[y] for y in years}
    _connect_bar_hover(canvas, ax_top, bars_top, data_by_year,
                       _fx_rate_tooltip(fx_data, avg_rate))
    _connect_bar_hover(canvas, ax_bot, bars_bot, data_by_year,
                       _fx_chg_tooltip(fx_data, avg_chg))

    return round(avg_rate, 2), round(avg_chg, 2)


# ── Feature 1: Draw Real Interest Rates ───────────────────────────────────────
def draw_real_rates(ax, fig, canvas, nominal_data, inflation_data, yr_from, yr_to, country_name):
    """Draw nominal rate, inflation, and real rate."""
    _clear_hover(canvas)
    
    years = [y for y in sorted(nominal_data) if yr_from <= y <= yr_to and y in inflation_data]
    if not years:
        ax.clear()
        canvas.draw()
        return None
        
    nom_rates = [nominal_data[y] for y in years]
    inf_rates = [inflation_data[y] for y in years]
    real_rates = [n - i for n, i in zip(nom_rates, inf_rates)]
    
    ax.clear()
    
    ax.plot(years, nom_rates, color=C_BLUE, linewidth=2, label="Nominal Policy Rate", zorder=3)
    ax.plot(years, inf_rates, color=C_ORANGE, linewidth=2, label="CPI Inflation", zorder=3)
    ax.plot(years, real_rates, color='#10b981', linewidth=2.5, label="Real Interest Rate", zorder=4)
    
    ax.axhline(0, color='#475569', linewidth=1, zorder=2)
    
    # Fill between for real rate positive/negative
    ax.fill_between(years, 0, real_rates, where=[r >= 0 for r in real_rates], color='#10b981', alpha=0.2, zorder=1)
    ax.fill_between(years, 0, real_rates, where=[r < 0 for r in real_rates], color=C_RED, alpha=0.3, zorder=1)
    
    ax.set_title(f'{country_name} Real Interest Rate Tracker ({yr_from}–{yr_to})')
    ax.set_ylabel('Rate (%)')
    ax.set_xlim(years[0] - 1 if years else yr_from, years[-1] + 1 if years else yr_to)
    
    ax.legend(fontsize=8, loc='upper left')
    fig.tight_layout()
    canvas.draw()
    
    return real_rates[-1] if real_rates else 0


# ── Feature 2: Draw Wealth Erosion Timeline ───────────────────────────────────
def draw_wealth_erosion(ax, fig, canvas, amount, base_rate, yr_from, yr_to):
    """Draw decay of purchasing power over time."""
    _clear_hover(canvas)
    ax.clear()
    
    if yr_to <= yr_from or base_rate == 0:
        canvas.draw()
        return 0
        
    years = list(range(yr_from, yr_to + 1))
    decay_values = [amount / ((1 + base_rate/100) ** (y - yr_from)) for y in years]
    
    ax.plot(years, decay_values, color=C_RED, linewidth=2.5, zorder=3)
    ax.fill_between(years, 0, decay_values, color=C_RED, alpha=0.15, zorder=1)
    
    halving_val = amount / 2.0
    halving_year = None
    for y, v in zip(years, decay_values):
        if v <= halving_val:
            halving_year = y
            break
            
    if halving_year:
        ax.axhline(halving_val, color=C_YELLOW, linestyle='--', linewidth=1.5, zorder=2)
        ax.axvline(halving_year, color=C_YELLOW, linestyle='--', linewidth=1.5, zorder=2)
        ax.plot([halving_year], [halving_val], marker='o', markersize=8, color=C_YELLOW, zorder=4)
        ax.text(halving_year + 0.5, halving_val * 1.05, f'Halves by {halving_year}', 
                color=C_YELLOW, fontweight='bold', fontsize=9)
    
    import matplotlib.ticker as ticker
    ax.yaxis.set_major_formatter(ticker.FuncFormatter(lambda x, p: f'₹{x:,.0f}'))
    
    ax.set_title(f'Wealth Erosion Timeline: ₹{amount:,.0f} at {base_rate:.1f}% Inflation')
    ax.set_ylabel('Real Purchasing Power (₹)')
    ax.set_xlim(years[0], years[-1])
    ax.set_ylim(0, amount * 1.1)
    
    fig.tight_layout()
    canvas.draw()
    
    return halving_year


# ── Feature 3: Draw Multi-Country Inflation ───────────────────────────────────
def draw_multi_country_inflation(ax, fig, canvas, multi_data, selected_countries, yr_from, yr_to):
    """Draw comparative inflation lines for multiple countries."""
    _clear_hover(canvas)
    ax.clear()
    
    colors = ['#2563eb', '#dc2626', '#16a34a', '#ea580c', '#9333ea', '#0891b2']
    
    plotted = 0
    for idx, country_code in enumerate(selected_countries):
        if country_code not in multi_data: continue
        
        c_data = multi_data[country_code]
        years = [y for y in sorted(c_data) if yr_from <= y <= yr_to]
        if not years: continue
            
        rates = [c_data[y] for y in years]
        c_color = colors[idx % len(colors)]
        
        ax.plot(years, rates, color=c_color, linewidth=2, label=country_code, zorder=3)
        plotted += 1
        
    if plotted > 0:
        ax.axhline(0, color='#475569', linewidth=1, zorder=2)
        ax.set_title(f'Multi-Country CPI Inflation ({yr_from}–{yr_to})')
        ax.set_ylabel('Inflation Rate (%)')
        ax.set_xlim(yr_from, yr_to)
        ax.legend(fontsize=8, loc='upper left', ncol=3)
    else:
        ax.text(0.5, 0.5, 'No data for selected countries/years', 
                ha='center', va='center', transform=ax.transAxes)
                
    fig.tight_layout()
    canvas.draw()
    return plotted


# ── Feature 1: Draw Real Interest Rates ───────────────────────────────────────
def draw_real_rates(ax, fig, canvas, nominal_data, inflation_data, yr_from, yr_to, country_name):
    """Draw nominal rate, inflation, and real rate."""
    _clear_hover(canvas)
    
    years = [y for y in sorted(nominal_data) if yr_from <= y <= yr_to and y in inflation_data]
    if not years:
        ax.clear()
        canvas.draw()
        return None
        
    nom_rates = [nominal_data[y] for y in years]
    inf_rates = [inflation_data[y] for y in years]
    real_rates = [n - i for n, i in zip(nom_rates, inf_rates)]
    
    ax.clear()
    
    ax.plot(years, nom_rates, color=C_BLUE, linewidth=2, label="Nominal Policy Rate", zorder=3)
    ax.plot(years, inf_rates, color=C_ORANGE, linewidth=2, label="CPI Inflation", zorder=3)
    ax.plot(years, real_rates, color='#10b981', linewidth=2.5, label="Real Interest Rate", zorder=4)
    
    ax.axhline(0, color='#475569', linewidth=1, zorder=2)
    
    # Fill between for real rate positive/negative
    ax.fill_between(years, 0, real_rates, where=[r >= 0 for r in real_rates], color='#10b981', alpha=0.2, zorder=1)
    ax.fill_between(years, 0, real_rates, where=[r < 0 for r in real_rates], color=C_RED, alpha=0.3, zorder=1)
    
    ax.set_title(f'{country_name} Real Interest Rate Tracker ({yr_from}–{yr_to})')
    ax.set_ylabel('Rate (%)')
    ax.set_xlim(years[0] - 1 if years else yr_from, years[-1] + 1 if years else yr_to)
    
    ax.legend(fontsize=8, loc='upper left')
    fig.tight_layout()
    canvas.draw()
    
    return real_rates[-1] if real_rates else 0


# ── Feature 2: Draw Wealth Erosion Timeline ───────────────────────────────────
def draw_wealth_erosion(ax, fig, canvas, amount, base_rate, yr_from, yr_to):
    """Draw decay of purchasing power over time."""
    _clear_hover(canvas)
    ax.clear()
    
    if yr_to <= yr_from or base_rate == 0:
        canvas.draw()
        return 0
        
    years = list(range(yr_from, yr_to + 1))
    decay_values = [amount / ((1 + base_rate/100) ** (y - yr_from)) for y in years]
    
    ax.plot(years, decay_values, color=C_RED, linewidth=2.5, zorder=3)
    ax.fill_between(years, 0, decay_values, color=C_RED, alpha=0.15, zorder=1)
    
    halving_val = amount / 2.0
    halving_year = None
    for y, v in zip(years, decay_values):
        if v <= halving_val:
            halving_year = y
            break
            
    if halving_year:
        ax.axhline(halving_val, color=C_YELLOW, linestyle='--', linewidth=1.5, zorder=2)
        ax.axvline(halving_year, color=C_YELLOW, linestyle='--', linewidth=1.5, zorder=2)
        ax.plot([halving_year], [halving_val], marker='o', markersize=8, color=C_YELLOW, zorder=4)
        ax.text(halving_year + 0.5, halving_val * 1.05, f'Halves by {halving_year}', 
                color=C_YELLOW, fontweight='bold', fontsize=9)
    
    import matplotlib.ticker as ticker
    ax.yaxis.set_major_formatter(ticker.FuncFormatter(lambda x, p: f'₹{x:,.0f}'))
    
    ax.set_title(f'Wealth Erosion Timeline: ₹{amount:,.0f} at {base_rate:.1f}% Inflation')
    ax.set_ylabel('Real Purchasing Power (₹)')
    ax.set_xlim(years[0], years[-1])
    ax.set_ylim(0, amount * 1.1)
    
    fig.tight_layout()
    canvas.draw()
    
    return halving_year


# ── Feature 3: Draw Multi-Country Inflation ───────────────────────────────────
def draw_multi_country_inflation(ax, fig, canvas, multi_data, selected_countries, yr_from, yr_to):
    """Draw comparative inflation lines for multiple countries."""
    _clear_hover(canvas)
    ax.clear()
    
    colors = ['#2563eb', '#dc2626', '#16a34a', '#ea580c', '#9333ea', '#0891b2']
    
    plotted = 0
    for idx, country_code in enumerate(selected_countries):
        if country_code not in multi_data: continue
        
        c_data = multi_data[country_code]
        years = [y for y in sorted(c_data) if yr_from <= y <= yr_to]
        if not years: continue
            
        rates = [c_data[y] for y in years]
        c_color = colors[idx % len(colors)]
        
        ax.plot(years, rates, color=c_color, linewidth=2, label=country_code, zorder=3)
        plotted += 1
        
    if plotted > 0:
        ax.axhline(0, color='#475569', linewidth=1, zorder=2)
        ax.set_title(f'Multi-Country CPI Inflation ({yr_from}–{yr_to})')
        ax.set_ylabel('Inflation Rate (%)')
        ax.set_xlim(yr_from, yr_to)
        ax.legend(fontsize=8, loc='upper left', ncol=3)
    else:
        ax.text(0.5, 0.5, 'No data for selected countries/years', 
                ha='center', va='center', transform=ax.transAxes)
                
    fig.tight_layout()
    canvas.draw()
    return plotted
