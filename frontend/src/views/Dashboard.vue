<template>
  <div class="dashboard">
    <header class="overview-heading">
      <div><h1>测试概览</h1><p>从用例到缺陷，掌握测试工作全貌。</p></div>
      <router-link class="overview-link" to="/testplans">查看测试计划 <span aria-hidden="true">↗</span></router-link>
    </header>
    <el-alert v-if="loadError" type="error" :closable="false" class="overview-error" title="统计数据加载失败，请刷新页面重试。" />
    <div class="stat-strip" :aria-busy="loading">
      <article v-for="item in statCards" :key="item.key" class="stat-card">
        <div class="stat-label">{{ item.label }}</div>
        <div class="stat-value">{{ loading || loadError ? '—' : stats[item.key] }}</div>
        <div class="stat-foot">{{ item.foot }}</div>
      </article>
    </div>

    <div class="chart-row">
      <el-card class="chart-card">
        <template #header>
          <div class="chart-head">
            <span>测试用例分布</span>
            <span class="chart-meta">按状态</span>
          </div>
        </template>
        <div ref="testCaseChart" class="chart-box"></div>
      </el-card>
      <el-card class="chart-card">
        <template #header>
          <div class="chart-head">
            <span>缺陷状态分布</span>
            <span class="chart-meta">按流转状态</span>
          </div>
        </template>
        <div ref="defectChart" class="chart-box"></div>
      </el-card>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, onBeforeUnmount } from 'vue'
import * as echarts from 'echarts'
import { getTestCaseStatistics } from '@/api/testcase'
import { getTestPlanStatistics } from '@/api/testplan'
import { getDefectStatistics } from '@/api/defect'
import { getApiTestStatistics } from '@/api/apitest'
import { useUserStore } from '@/stores/user'

const testCaseChart = ref()
const defectChart = ref()
const loading = ref(true)
const loadError = ref(false)
const stats = ref({
  testCases: 0,
  testPlans: 0,
  defects: 0,
  apiTests: 0
})

const statCards = [
  { key: 'testCases', label: '测试用例', foot: '平台基线用例总数', tone: 'cobalt' },
  { key: 'testPlans', label: '测试计划', foot: '手动与自动化编排', tone: 'sky' },
  { key: 'defects', label: '缺陷数量', foot: '待跟踪与已关闭合计', tone: 'amber' },
  { key: 'apiTests', label: 'API 测试', foot: '接口测试执行记录', tone: 'green' }
]

const userStore = useUserStore()
let testCaseChartInstance = null
let defectChartInstance = null

const loadStats = async () => {
  // 只在用户登录后加载统计数据
  if (!userStore.isLoggedIn) {
    console.log('用户未登录，跳过加载统计数据')
    return
  }

  try {
    const [testCaseRes, testPlanRes, defectRes, apiTestRes] = await Promise.all([
      getTestCaseStatistics(),
      getTestPlanStatistics(),
      getDefectStatistics(),
      getApiTestStatistics()
    ])

    stats.value = {
      testCases: testCaseRes.data.total,
      testPlans: testPlanRes.data.total,
      defects: defectRes.data.total,
      apiTests: apiTestRes.data.total
    }

    initTestCaseChart(testCaseRes.data)
    initDefectChart(defectRes.data)
  } catch (error) {
    loadError.value = true
    console.error('加载统计数据失败', error)
  } finally {
    loading.value = false
  }
}

const initTestCaseChart = (data) => {
  if (!testCaseChart.value) return

  testCaseChartInstance = echarts.init(testCaseChart.value)
  testCaseChartInstance.setOption({
    color: ['#87a4b6', '#087fad', '#d4e1e8'],
    animation: !window.matchMedia('(prefers-reduced-motion: reduce)').matches,
    tooltip: {
      trigger: 'item',
      backgroundColor: 'rgba(255,255,255,0.92)',
      borderColor: 'rgba(148,163,184,0.35)',
      textStyle: { color: '#101a2c' }
    },
    legend: {
      orient: 'vertical',
      left: 8,
      top: 'middle',
      icon: 'circle',
      itemWidth: 8,
      itemHeight: 8,
      textStyle: { color: '#5b6b84', fontSize: 12 }
    },
    series: [
      {
        name: '测试用例',
        type: 'pie',
        radius: ['52%', '74%'],
        center: ['62%', '50%'],
        itemStyle: { borderColor: 'rgba(255,255,255,0.85)', borderWidth: 2 },
        label: { show: false },
        data: [
          { value: data.draft, name: '草稿' },
          { value: data.active, name: '激活' },
          { value: data.archived, name: '归档' }
        ]
      }
    ]
  })
}

const initDefectChart = (data) => {
  if (!defectChart.value) return

  defectChartInstance = echarts.init(defectChart.value)
  defectChartInstance.setOption({
    color: ['#c15a61', '#bd8a3b', '#328973', '#91a6b2'],
    animation: !window.matchMedia('(prefers-reduced-motion: reduce)').matches,
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: 'shadow', shadowStyle: { color: 'rgba(37,99,235,0.06)' } },
      backgroundColor: 'rgba(255,255,255,0.92)',
      borderColor: 'rgba(148,163,184,0.35)',
      textStyle: { color: '#101a2c' }
    },
    grid: { left: 36, right: 16, top: 20, bottom: 28 },
    xAxis: {
      type: 'category',
      data: ['新建', '处理中', '已解决', '已关闭'],
      axisLine: { lineStyle: { color: 'rgba(148,163,184,0.45)' } },
      axisTick: { show: false },
      axisLabel: { color: '#5b6b84' }
    },
    yAxis: {
      type: 'value',
      minInterval: 1,
      splitLine: { lineStyle: { color: 'rgba(148,163,184,0.18)' } },
      axisLabel: { color: '#5b6b84' }
    },
    series: [
      {
        name: '缺陷数量',
        type: 'bar',
        colorBy: 'data',
        barWidth: 30,
        itemStyle: { borderRadius: [6, 6, 2, 2] },
        data: [data.new, data.in_progress, data.resolved, data.closed]
      }
    ]
  })
}

let chartObserver
onMounted(() => {
  loadStats()
  chartObserver = new ResizeObserver(() => {
    testCaseChartInstance?.resize()
    defectChartInstance?.resize()
  })
  chartObserver.observe(testCaseChart.value)
  chartObserver.observe(defectChart.value)
})

onBeforeUnmount(() => {
  chartObserver?.disconnect()
  testCaseChartInstance?.dispose()
  defectChartInstance?.dispose()
})
</script>

<style scoped>
.dashboard { padding: 0; }
.overview-heading { display: flex; justify-content: space-between; align-items: center; gap: 20px; padding: 12px 0 28px; }
.overview-heading h1 { font-size: 30px; font-weight: 700; letter-spacing: -.04em; color: var(--ink-900); }
.overview-heading p { margin-top: 6px; color: var(--ink-600); }
.overview-link { color: var(--cobalt-deep); text-decoration: none; font-weight: 600; display: flex; align-items: center; gap: 12px; }
.overview-link:hover { text-decoration: underline; }
.overview-error { margin-bottom: 16px; }
.stat-strip { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); padding: 26px 0; border-top: 1px solid #cddfe6; border-bottom: 1px solid #cddfe6; margin-bottom: 28px; }
.stat-card { padding: 0 26px; border-right: 1px solid #cddfe6; }
.stat-card:first-child { padding-left: 0; }
.stat-card:last-child { border-right: 0; }
.stat-label { font-size: 14px; color: var(--ink-600); }
.stat-value { font-family: var(--font-display); font-size: 46px; font-weight: 600; line-height: 1.2; font-variant-numeric: tabular-nums; margin: 8px 0; color: var(--ink-900); }
.stat-foot { font-size: 12px; color: var(--ink-600); }
.chart-row { display: grid; grid-template-columns: minmax(0, .95fr) minmax(0, 1.3fr); gap: 24px; }
.chart-card { min-width: 0; }
.chart-head { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.chart-meta { font-size: 12px; font-weight: 400; color: var(--ink-600); }
.chart-box { height: 320px; }
@media (max-width: 1100px) { .chart-row { grid-template-columns: 1fr; } }
@media (max-width: 760px) {
  .overview-heading { padding: 12px 0 24px; align-items: flex-start; flex-direction: column; gap: 12px; }
  .overview-heading h1 { font-size: 26px; }
  .stat-strip { grid-template-columns: repeat(2, minmax(0, 1fr)); padding: 0; }
  .stat-card, .stat-card:first-child { padding: 18px 12px; }
  .stat-card:nth-child(2) { border-right: 0; }
  .stat-card:nth-child(-n+2) { border-bottom: 1px solid #cddfe6; }
  .stat-value { font-size: 36px; }
  .chart-row { gap: 16px; }
  .chart-box { height: 280px; }
}
</style>
