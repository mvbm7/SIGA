<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { Maximize2 } from '@lucide/vue'
import { init, use, type EChartsType, type EChartsCoreOption } from 'echarts/core'
import { BarChart, LineChart, PieChart, TreemapChart } from 'echarts/charts'
import { AriaComponent, GridComponent, LegendComponent, TooltipComponent, DataZoomComponent } from 'echarts/components'
import { SVGRenderer } from 'echarts/renderers'
import { useProfilePreferences } from '../stores/profilePreferences'
import { useTheme } from '../stores/theme'
import type { Point } from '../types'
import { number } from '../services/format'

use([BarChart, LineChart, PieChart, TreemapChart, AriaComponent, GridComponent, LegendComponent, TooltipComponent, DataZoomComponent, SVGRenderer])

const props = defineProps<{ title: string; subtitle: string; points: Point[]; kind: 'bar' | 'horizontal' | 'line' | 'pie' | 'treemap'; unit?: string; modalDetails?: boolean }>()
const emit = defineEmits<{ details: [trigger: HTMLButtonElement] }>()
const detailsButton = ref<HTMLButtonElement>()
function openFromPanel(event: MouseEvent) {
  const target = event.target
  if (detailsButton.value && target instanceof Element && !target.closest('.chart, button, a, details')) {
    emit('details', detailsButton.value)
  }
}
const element = ref<HTMLElement>()
const theme = useTheme()
const profilePreferences = useProfilePreferences()
let chart: EChartsType | undefined
let observer: ResizeObserver | undefined
let viewport: IntersectionObserver | undefined
let motion: MediaQueryList | undefined
let visible = false
let previousKind: typeof props.kind | undefined
const reducedMotion = ref(false)

function updateMotion() {
  reducedMotion.value = profilePreferences.values.reduzir_movimento || (motion?.matches ?? false)
}
const chartOptions = computed<EChartsCoreOption>(() => {
  const background = theme.dark ? "dark" : "light"
  const css = getComputedStyle(element.value ?? document.documentElement)
  const colors = ['--chart-1', '--chart-2', '--chart-3', '--chart-4', '--chart-5'].map(key => css.getPropertyValue(key).trim())
  const accent = css.getPropertyValue('--accent').trim()
  const text = css.getPropertyValue('--muted').trim()
  const grid = css.getPropertyValue('--border').trim()
  const horizontal = props.kind === 'horizontal'
  const entries = props.points.map((point, index) => ({
    id: point.ausente ? "sem-classificacao" : String(point.chave ?? point.nome),
    name: point.nome, value: point.total, index,
    itemStyle: point.cor ? { color: css.getPropertyValue('--chart-' + point.cor).trim() } : undefined,
  }))
  const category = { type: 'category', data: entries.map(entry => entry.name), axisLabel: { width: 112, overflow: 'truncate', color: text }, axisLine: { lineStyle: { color: grid } } }
  const value = { type: 'value', minInterval: 1, axisLabel: { color: text }, splitLine: { lineStyle: { color: grid } } }
  const common = {
    darkMode: background === "dark",
    animation: !reducedMotion.value,
    animationDuration: 700,
    animationDurationUpdate: 650,
    animationEasing: 'cubicOut' as const,
    animationEasingUpdate: 'cubicInOut' as const,
    animationDelay: (index: number) => Math.min(index, 10) * 35,
    animationDelayUpdate: (index: number) => Math.min(index, 10) * 20,
    textStyle: { fontFamily: 'Inter', color: text },
    color: colors,
    aria: { enabled: true, decal: { show: true } },
    tooltip: {
      trigger: props.kind === 'line' ? 'axis' : 'item',
      renderMode: 'richText',
      formatter: (raw: { dataIndex: number } | { dataIndex: number }[]) => {
        const item = props.points[(Array.isArray(raw) ? raw[0] : raw)?.dataIndex]
        return item ? item.nome + '\n' + number.format(item.total) + ' ' + (props.unit ?? 'bens')
          + (item.percentual === undefined ? '' : ' · ' + number.format(item.percentual) + '%') : ''
      },
    },
  }
  if (props.kind === 'pie') return { ...common, legend: { show: profilePreferences.values.legenda, type: 'scroll', bottom: 0, textStyle: { color: text } },
    series: [{ id: 'patrimonio', type: 'pie', animationType: 'scale', center: ['50%', '44%'], radius: ['49%', '73%'], label: { show: false }, data: entries }] }
  if (props.kind === 'treemap') return { ...common, series: [{ id: 'patrimonio', type: 'treemap', roam: false, nodeClick: false, breadcrumb: { show: false }, data: entries }] }
  return {
    ...common,
    grid: { left: horizontal ? 122 : 46, right: 20, top: 18, bottom: entries.length > 10 ? 54 : 36 },
    xAxis: horizontal ? value : category,
    yAxis: horizontal ? { ...category, inverse: true } : value,
    dataZoom: entries.length > 10 ? [{ type: 'slider', ...(horizontal ? { yAxisIndex: 0 } : { xAxisIndex: 0 }) }] : [],
    series: props.kind === 'line'
      ? [{ id: 'patrimonio', type: 'line', data: entries, itemStyle: { color: accent }, lineStyle: { width: 3 },
          areaStyle: { opacity: 0.16 }, smooth: false, symbolSize: 7 }]
      : [{ id: 'patrimonio', type: 'bar', data: entries, barMaxWidth: 38, itemStyle: { borderRadius: horizontal ? [0, 6, 6, 0] : [6, 6, 0, 0] } }],
  }
})

function render() {
  if (!element.value || !visible || !props.points.length) return
  chart ??= init(element.value, undefined, { renderer: 'svg' })
  chart.setOption(chartOptions.value, { notMerge: previousKind !== props.kind, replaceMerge: ['dataZoom'] })
  previousKind = props.kind
}
onMounted(() => {
  if (!element.value) return
  motion = window.matchMedia('(prefers-reduced-motion: reduce)')
  updateMotion()
  motion.addEventListener('change', updateMotion)
  if (typeof IntersectionObserver === 'undefined' || reducedMotion.value) {
    visible = true
    render()
  } else {
    viewport = new IntersectionObserver(entries => {
      if (!entries.some(entry => entry.isIntersecting)) return
      visible = true
      viewport?.disconnect()
      render()
    }, { threshold: 0.15 })
    viewport.observe(element.value)
  }
  if (typeof ResizeObserver !== 'undefined') {
    observer = new ResizeObserver(() => chart?.resize())
    observer.observe(element.value)
  }
})
watch([() => props.points, () => props.kind, () => theme.dark, () => profilePreferences.values.legenda], render, { flush: 'post' })
watch(() => profilePreferences.values.reduzir_movimento, updateMotion)
watch(reducedMotion, reduce => {
  if (reduce) {
    visible = true
    viewport?.disconnect()
    chart?.clear()
    previousKind = undefined
  }
  render()
}, { flush: 'post' })
onBeforeUnmount(() => {
  viewport?.disconnect()
  observer?.disconnect()
  motion?.removeEventListener('change', updateMotion)
  chart?.dispose()
})
</script>

<template>
  <article class="panel chart-panel" :data-tone="{ horizontal: 'teal', bar: 'indigo', line: 'blue', pie: 'violet', treemap: 'slate' }[kind]" :class="{ 'chart-panel-details': modalDetails }" @click="openFromPanel">
    <div class="chart-heading">
      <h2>{{ title }}</h2>
      <button v-if="modalDetails" ref="detailsButton" type="button" class="button secondary" aria-haspopup="dialog"
        :aria-label="'Detalhes de ' + title" @click="detailsButton && emit('details', detailsButton)"><Maximize2 :size="15" aria-hidden="true" /> Detalhes</button>
    </div>
    <p class="muted">{{ subtitle }}</p>
    <p v-if="!points.length" class="empty" role="status">Sem dados para este recorte.</p>
    <div ref="element" v-show="points.length" class="chart" role="img" :aria-label="title + (modalDetails ? '. Use o botão Detalhes para consultar a tabela.' : '. Valores disponíveis na tabela a seguir.')" />
    <details v-if="points.length && !modalDetails">
      <summary>Ver dados</summary>
      <div class="table-wrap" tabindex="0" role="region" :aria-label="'Dados de ' + title"><table>
        <thead><tr><th scope="col">Grupo</th><th scope="col">Total</th><th v-if="points[0]?.percentual !== undefined" scope="col">Percentual</th></tr></thead>
        <tbody><tr v-for="(point, index) in points" :key="index"><td><slot name="group" :point="point">{{ point.nome }}</slot></td><td>{{ number.format(point.total) }}</td><td v-if="point.percentual !== undefined">{{ number.format(point.percentual) }}%</td></tr></tbody>
      </table></div>
    </details>
  </article>
</template>


<style scoped>
.chart-panel-details { cursor: pointer; }
.chart-panel-details .chart { cursor: default; }
.chart-heading { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: baseline; gap: .5rem 1rem; }
</style>
