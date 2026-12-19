import { BarChart, LineChart, PieChart } from 'echarts/charts';
import { GridComponent, LegendComponent, TooltipComponent } from 'echarts/components';
import { init, use as registerECharts, type ECharts, type EChartsCoreOption } from 'echarts/core';
import { CanvasRenderer } from 'echarts/renderers';
import { useEffect, useRef } from 'react';

registerECharts([BarChart, LineChart, PieChart, GridComponent, TooltipComponent, LegendComponent, CanvasRenderer]);

export interface ThemeTokens {
  primary: string;
  accent: string;
  info: string;
  success: string;
  danger: string;
  text: string;
  textMuted: string;
  border: string;
  surface: string;
}

export function readChartTokens(): ThemeTokens {
  const s = getComputedStyle(document.documentElement);
  const v = (name: string) => s.getPropertyValue(name).trim();
  return {
    primary: v('--primary'),
    accent: v('--accent'),
    info: v('--info'),
    success: v('--success'),
    danger: v('--danger'),
    text: v('--text'),
    textMuted: v('--text-muted'),
    border: v('--border'),
    surface: v('--surface'),
  };
}

export function EChart({
  option,
  ariaLabel,
  className = 'h-72 w-full',
}: {
  option: (tokens: ThemeTokens) => EChartsCoreOption;
  ariaLabel: string;
  className?: string;
}) {
  const hostRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<ECharts | null>(null);

  useEffect(() => {
    const el = hostRef.current;
    if (!el) return;
    const chart = init(el);
    chartRef.current = chart;

    const render = () => {
      chart.setOption(option(readChartTokens()), true);
    };
    render();

    const ro = new ResizeObserver(() => chart.resize());
    ro.observe(el);

    const mo = new MutationObserver(() => render());
    mo.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ['data-theme', 'class'],
    });

    const mq = window.matchMedia?.('(prefers-color-scheme: dark)');
    mq?.addEventListener?.('change', render);

    return () => {
      mq?.removeEventListener?.('change', render);
      mo.disconnect();
      ro.disconnect();
      chart.dispose();
      chartRef.current = null;
    };
  }, [option]);

  return <div ref={hostRef} role="img" aria-label={ariaLabel} className={className} />;
}
