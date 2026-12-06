"use client";

import { useEffect, useRef } from "react";
import * as echarts from "echarts";

interface EChartBoxProps {
  option: echarts.EChartsCoreOption;
  className?: string;
  onPointClick?: (params: unknown) => void;
}

export function EChartBox({
  option,
  className = "h-[420px] w-full",
  onPointClick,
}: EChartBoxProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<echarts.ECharts | null>(null);
  const clickHandlerRef = useRef(onPointClick);

  useEffect(() => {
    clickHandlerRef.current = onPointClick;
  }, [onPointClick]);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const chart = echarts.init(el, undefined, { renderer: "canvas" });
    chartRef.current = chart;

    chart.on("click", (params: unknown) => {
      clickHandlerRef.current?.(params);
    });

    const observer = new ResizeObserver(() => {
      chart.resize();
    });
    observer.observe(el);

    return () => {
      observer.disconnect();
      chart.dispose();
      chartRef.current = null;
    };
  }, []);

  useEffect(() => {
    chartRef.current?.setOption(option, { notMerge: true });
  }, [option]);

  return <div ref={containerRef} className={className} />;
}
