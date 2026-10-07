<template>
  <div class="testplans-page">
    <el-card>
      <template #header>
        <div class="card-header">
          <span>测试计划管理（手动 + 自动化统一编排）</span>
          <el-button type="primary" @click="showAddDialog">新增计划</el-button>
        </div>
      </template>

      <el-form :inline="true" :model="filters" class="filter-form">
        <el-form-item label="计划名称">
          <el-input v-model="filters.search" placeholder="按名称/描述搜索" clearable style="width: 180px"
                    @keyup.enter="loadTestPlans" @clear="loadTestPlans" />
        </el-form-item>
        <el-form-item label="测试类型">
          <el-select v-model="filters.plan_mode" placeholder="全部" clearable style="width: 130px"
                     @change="loadTestPlans">
            <el-option label="手动测试" value="manual" />
            <el-option label="自动化测试" value="automation" />
            <el-option label="手动+自动化" value="mixed" />
          </el-select>
        </el-form-item>
        <el-form-item label="状态">
          <el-select v-model="filters.status" placeholder="全部" clearable style="width: 110px"
                     @change="loadTestPlans">
            <el-option label="草稿" value="draft" />
            <el-option label="进行中" value="active" />
            <el-option label="已完成" value="completed" />
            <el-option label="已取消" value="cancelled" />
          </el-select>
        </el-form-item>
        <el-form-item label="关联版本">
          <el-cascader v-model="filters.versionPath" :options="versionOptions"
                       placeholder="全部版本" clearable style="width: 220px"
                       :props="{ value: 'id', label: 'name', children: 'children' }"
                       @change="loadTestPlans" />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="loadTestPlans">查询</el-button>
          <el-button @click="resetFilters">重置</el-button>
        </el-form-item>
      </el-form>

      <el-table :data="testPlans" v-loading="loading" border>
        <el-table-column prop="name" label="计划名称" min-width="150" show-overflow-tooltip />
        <el-table-column label="计划类型" width="110" align="center">
          <template #default="{ row }">
            <el-tag v-if="row.manual_count > 0 && row.automation_count > 0" size="small" type="warning">手动+自动</el-tag>
            <el-tag v-else-if="row.automation_count > 0" size="small" type="danger">自动化</el-tag>
            <el-tag v-else-if="row.manual_count > 0" size="small" type="primary">手动</el-tag>
            <el-tag v-else size="small" type="info" effect="plain">未编排</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="用例构成" width="140" align="center">
          <template #default="{ row }">
            <span style="font-size: 12px">
              <span style="color: #409EFF">手动 {{ row.manual_count }}</span> /
              <span style="color: #E6A23C">自动 {{ row.automation_count }}</span>
            </span>
          </template>
        </el-table-column>
        <el-table-column label="关联版本" width="150">
          <template #default="{ row }">
            <span v-if="row.product_name" style="font-size: 12px">{{ row.product_name }} / {{ row.version_name }}</span>
            <span v-else style="color: #909399">-</span>
          </template>
        </el-table-column>
        <el-table-column prop="status" label="状态" width="85" align="center">
          <template #default="{ row }">
            <el-tag :type="getStatusType(row.status)" size="small">{{ getStatusText(row.status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="通过/失败/未执行" width="130" align="center">
          <template #default="{ row }">
            <span style="color: #67C23A">{{ row.passed_count }}</span> /
            <span style="color: #F56C6C">{{ row.failed_count }}</span> /
            <span style="color: #909399">{{ row.not_run_count }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="created_by_name" label="创建人" width="85" />
        <el-table-column prop="start_date" label="起止日期" width="170">
          <template #default="{ row }"><span style="font-size: 12px">{{ row.start_date }} ~ {{ row.end_date }}</span></template>
        </el-table-column>
        <el-table-column label="操作" width="280" align="center">
          <template #default="{ row }">
            <el-button type="primary" size="small" @click="handleView(row)">详情</el-button>
            <el-button type="success" size="small" @click="handleExecutePlan(row)">执行计划</el-button>
            <el-button type="warning" size="small" @click="handleEdit(row)">编辑</el-button>
            <el-button type="danger" size="small" @click="handleDelete(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>

      <el-pagination
        v-model:current-page="pagination.page"
        v-model:page-size="pagination.size"
        :total="pagination.total"
        :page-sizes="[10, 20, 50, 100]"
        layout="total, sizes, prev, pager, next, jumper"
        @size-change="loadTestPlans"
        @current-change="loadTestPlans"
        style="margin-top: 20px; justify-content: center"
      />
    </el-card>

    <!-- 计划编辑 -->
    <el-dialog v-model="dialogVisible" :title="dialogTitle" width="600px">
      <el-form ref="formRef" :model="form" :rules="rules" label-width="100px">
        <el-form-item label="计划名称" prop="name">
          <el-input v-model="form.name" />
        </el-form-item>
        <el-form-item label="测试类型" prop="plan_mode">
          <el-radio-group v-model="form.plan_mode">
            <el-radio-button value="manual">手动测试</el-radio-button>
            <el-radio-button value="automation">自动化测试</el-radio-button>
            <el-radio-button value="mixed">手动+自动化</el-radio-button>
          </el-radio-group>
          <div style="font-size: 12px; color: #909399; margin-top: 4px; width: 100%">
            决定添加用例时的默认类型：手动=人工逐条记录结果；自动化=绑定自动化任务由平台执行；混合=两者皆有
          </div>
        </el-form-item>
        <el-form-item label="计划描述">
          <el-input v-model="form.description" type="textarea" :rows="3" />
        </el-form-item>
        <el-form-item label="关联版本">
          <el-cascader v-model="form.versionPath" :options="versionOptions"
                       placeholder="选择产品/项目/版本（可不选）" clearable
                       :props="{ value: 'id', label: 'name', children: 'children' }"
                       style="width: 100%" />
        </el-form-item>
        <el-row :gutter="20">
          <el-col :span="12">
            <el-form-item label="状态" prop="status">
              <el-select v-model="form.status">
                <el-option label="草稿" value="draft" />
                <el-option label="进行中" value="active" />
                <el-option label="已完成" value="completed" />
                <el-option label="已取消" value="cancelled" />
              </el-select>
            </el-form-item>
          </el-col>
        </el-row>
        <el-row :gutter="20">
          <el-col :span="12">
            <el-form-item label="开始日期" prop="start_date">
              <el-date-picker v-model="form.start_date" type="date" value-format="YYYY-MM-DD" style="width: 100%" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="结束日期" prop="end_date">
              <el-date-picker v-model="form.end_date" type="date" value-format="YYYY-MM-DD" style="width: 100%" />
            </el-form-item>
          </el-col>
        </el-row>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitLoading" @click="handleSubmit">确定</el-button>
      </template>
    </el-dialog>

    <!-- 计划详情 -->
    <el-dialog v-model="detailVisible" :title="`计划详情 - ${currentPlan.name || ''}`" width="1080px">
      <el-descriptions :column="3" border size="small">
        <el-descriptions-item label="测试类型">
          <el-tag size="small" :type="planModeTagType(currentPlan.plan_mode)">
            {{ currentPlan.plan_mode_display || planModeText(currentPlan.plan_mode) }}
          </el-tag>
        </el-descriptions-item>
        <el-descriptions-item label="状态">
          <el-tag :type="getStatusType(currentPlan.status)" size="small">{{ getStatusText(currentPlan.status) }}</el-tag>
        </el-descriptions-item>
        <el-descriptions-item label="关联版本">
          {{ currentPlan.product_name ? `${currentPlan.product_name} / ${currentPlan.version_name}` : '-' }}
        </el-descriptions-item>
        <el-descriptions-item label="起止日期" :span="2">{{ currentPlan.start_date }} ~ {{ currentPlan.end_date }}</el-descriptions-item>
      </el-descriptions>

      <!-- 聚合统计 -->
      <el-card v-if="planStats" shadow="never" style="margin-top: 12px">
        <div style="display: flex; gap: 24px; flex-wrap: wrap; align-items: center">
          <span>总计 <b>{{ planStats.total }}</b>（手动 {{ planStats.manual_total }} / 自动 {{ planStats.automation_total }}）</span>
          <span style="color: #909399">未执行 {{ planStats.not_run }}</span>
          <span style="color: #409EFF">执行中 {{ planStats.running }}</span>
          <span style="color: #67C23A">通过 {{ planStats.passed }}</span>
          <span style="color: #F56C6C">失败 {{ planStats.failed }}</span>
          <span style="color: #E6A23C">阻塞 {{ planStats.blocked }}</span>
          <el-tag type="success" size="large">通过率 {{ planStats.pass_rate }}%</el-tag>
        </div>
      </el-card>

      <div style="margin-top: 12px; display: flex; gap: 10px">
        <el-button type="primary" size="small" @click="showAddCaseDialog">添加用例</el-button>
        <el-button type="success" size="small" @click="handleExecutePlan(currentPlan)">执行计划</el-button>
        <el-button size="small" @click="refreshAutoResults" v-if="hasRunningAuto">同步自动结果</el-button>
        <el-button size="small" @click="showReport">查看报告</el-button>
      </div>

      <el-table :data="currentPlan.plan_cases" border size="small" style="margin-top: 10px" max-height="420">
        <el-table-column prop="test_case_number" label="用例编号" width="140">
          <template #default="{ row }">
            <span style="font-family: monospace">{{ row.test_case_number }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="test_case_title" label="用例名称" min-width="170" show-overflow-tooltip />
        <el-table-column prop="test_case_module" label="模块" width="100" />
        <el-table-column label="类型" width="80" align="center">
          <template #default="{ row }">
            <el-tag size="small" :type="row.case_type === 'automation' ? 'warning' : 'primary'">
              {{ row.case_type === 'automation' ? '自动化' : '手动' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="自动化任务" width="130">
          <template #default="{ row }">
            <span v-if="row.automation_task_name" style="font-size: 12px">{{ row.automation_task_name }}</span>
            <span v-else style="color: #909399">-</span>
          </template>
        </el-table-column>
        <el-table-column prop="test_case_priority" label="优先级" width="75" align="center">
          <template #default="{ row }">
            <el-tag size="small" :type="getPriorityType(row.test_case_priority)">{{ row.test_case_priority }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="执行状态" width="95" align="center">
          <template #default="{ row }">
            <el-tag size="small" :type="getExecutionStatusType(row.execution_status)">
              {{ getExecutionStatusText(row.execution_status) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="actual_result" label="实际结果" min-width="130" show-overflow-tooltip />
        <el-table-column prop="executed_by_name" label="执行人" width="85" />
        <el-table-column label="操作" width="150" align="center">
          <template #default="{ row }">
            <el-button v-if="row.case_type === 'manual'" type="primary" size="small" @click="handleExecute(row)">记录结果</el-button>
            <el-button type="danger" size="small" plain @click="handleRemoveCase(row)">移除</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-dialog>

    <!-- 添加用例（手动/自动 + 绑任务） -->
    <el-dialog v-model="addCaseVisible" title="添加用例到计划" width="700px">
      <el-form :inline="true" style="margin-bottom: 8px">
        <el-form-item label="用例类型">
          <el-radio-group v-model="addCaseForm.case_type">
            <el-radio value="manual">手动</el-radio>
            <el-radio value="automation">自动化</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item v-if="addCaseForm.case_type === 'automation'" label="自动化任务">
          <el-select v-model="addCaseForm.automation_task_id" placeholder="选择绑定的自动化任务"
                     style="width: 260px" filterable>
            <el-option v-for="t in automationTasks" :key="t.id" :label="t.name" :value="t.id" />
          </el-select>
        </el-form-item>
      </el-form>
      <el-input v-model="caseSearch" placeholder="搜索用例编号/名称" clearable
                style="margin-bottom: 8px" @change="loadAvailableCases" />
      <el-table :data="availableCases" @selection-change="handleCaseSelection" border size="small" height="300">
        <el-table-column type="selection" width="45" />
        <el-table-column prop="case_number" label="用例编号" width="140">
          <template #default="{ row }">
            <span style="font-family: monospace">{{ row.case_number }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="title" label="用例名称" min-width="180" show-overflow-tooltip />
        <el-table-column prop="module" label="模块" width="100" />
        <el-table-column prop="priority" label="优先级" width="80" align="center" />
      </el-table>
      <template #footer>
        <el-button @click="addCaseVisible = false">取消</el-button>
        <el-button type="primary" :loading="addCaseLoading" @click="handleAddCases">
          添加选中（{{ selectedCases.length }}）
        </el-button>
      </template>
    </el-dialog>

    <!-- 手动记录结果 -->
    <el-dialog v-model="executeVisible" title="记录执行结果（手动用例）" width="560px">
      <el-form ref="executeFormRef" :model="executeForm" :rules="executeRules" label-width="100px">
        <el-form-item label="执行状态" prop="execution_status">
          <el-select v-model="executeForm.execution_status">
            <el-option label="未执行" value="not_run" />
            <el-option label="通过" value="passed" />
            <el-option label="失败" value="failed" />
            <el-option label="阻塞" value="blocked" />
            <el-option label="跳过" value="skipped" />
          </el-select>
        </el-form-item>
        <el-form-item label="实际结果">
          <el-input v-model="executeForm.actual_result" type="textarea" :rows="4" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="executeVisible = false">取消</el-button>
        <el-button type="primary" :loading="executeLoading" @click="handleExecuteSubmit">确定</el-button>
      </template>
    </el-dialog>

    <!-- 计划报告 -->
    <el-dialog v-model="reportVisible" title="测试计划报告" width="860px">
      <div v-if="planReport">
        <el-descriptions :column="2" border size="small">
          <el-descriptions-item label="计划名称">{{ planReport.plan.name }}</el-descriptions-item>
          <el-descriptions-item label="状态">{{ planReport.plan.status }}</el-descriptions-item>
          <el-descriptions-item label="关联版本">{{ planReport.plan.version || '-' }}</el-descriptions-item>
          <el-descriptions-item label="起止日期">{{ planReport.plan.start_date }} ~ {{ planReport.plan.end_date }}</el-descriptions-item>
          <el-descriptions-item label="创建人">{{ planReport.plan.created_by }}</el-descriptions-item>
          <el-descriptions-item label="生成时间">{{ planReport.generated_at }}</el-descriptions-item>
        </el-descriptions>
        <div style="margin: 12px 0; display: flex; gap: 20px; font-size: 14px">
          <span>总计 <b>{{ planReport.statistics.total }}</b></span>
          <span style="color: #67C23A">通过 {{ planReport.statistics.passed }}</span>
          <span style="color: #F56C6C">失败 {{ planReport.statistics.failed }}</span>
          <span style="color: #909399">未执行 {{ planReport.statistics.not_run }}</span>
          <el-tag type="success">通过率 {{ planReport.statistics.pass_rate }}%</el-tag>
        </div>
        <el-table :data="planReport.details" border size="small" max-height="380">
          <el-table-column prop="case_number" label="用例编号" width="140">
            <template #default="{ row }">
              <span style="font-family: monospace">{{ row.case_number }}</span>
            </template>
          </el-table-column>
          <el-table-column prop="title" label="用例名称" min-width="160" show-overflow-tooltip />
          <el-table-column prop="case_type" label="类型" width="70" align="center" />
          <el-table-column prop="execution_status" label="执行状态" width="90" align="center" />
          <el-table-column prop="automation_task" label="自动化任务" width="120" show-overflow-tooltip />
          <el-table-column prop="executed_at" label="执行时间" width="150" />
        </el-table>
      </div>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  getTestPlanList, createTestPlan, updateTestPlan, deleteTestPlan, getTestPlanDetail,
  addCasesToPlan, removeCaseFromPlan, executeCase,
  executePlan, syncPlanResults, getPlanStatistics, getPlanReport
} from '@/api/testplan'
import { getTestCaseList } from '@/api/testcase'
import { getProductTree, getTaskList } from '@/api/products'
import { getTaskList as getAutoTaskList } from '@/api/automation'

const loading = ref(false)
const submitLoading = ref(false)
const addCaseLoading = ref(false)
const executeLoading = ref(false)
const dialogVisible = ref(false)
const detailVisible = ref(false)
const addCaseVisible = ref(false)
const executeVisible = ref(false)
const reportVisible = ref(false)
const isEdit = ref(false)
const formRef = ref()
const executeFormRef = ref()
const testPlans = ref([])
const availableCases = ref([])
const selectedCases = ref([])
const currentPlan = ref({})
const currentCase = ref({})
const caseSearch = ref('')
const planStats = ref(null)
const planReport = ref(null)
const automationTasks = ref([])
const versionOptions = ref([])

const pagination = reactive({ page: 1, size: 20, total: 0 })

const filters = reactive({ search: '', plan_mode: '', status: '', versionPath: [] })

const form = reactive({
  id: null, name: '', description: '', status: 'draft', plan_mode: 'manual',
  start_date: '', end_date: '', version: null, versionPath: []
})

const addCaseForm = reactive({ case_type: 'manual', automation_task_id: null })

const executeForm = reactive({ execution_status: 'passed', actual_result: '' })

const rules = {
  name: [{ required: true, message: '请输入计划名称', trigger: 'blur' }],
  status: [{ required: true, message: '请选择状态', trigger: 'change' }],
  start_date: [{ required: true, message: '请选择开始日期', trigger: 'change' }],
  end_date: [{ required: true, message: '请选择结束日期', trigger: 'change' }]
}

const executeRules = {
  execution_status: [{ required: true, message: '请选择执行状态', trigger: 'change' }]
}

const dialogTitle = computed(() => isEdit.value ? '编辑计划' : '新增计划')

const hasRunningAuto = computed(() =>
  (currentPlan.value.plan_cases || []).some(c => c.case_type === 'automation' && c.execution_status === 'running'))

// 版本级联选项（产品→项目→版本）
const loadVersionOptions = async () => {
  try {
    const res = await getProductTree()
    const products = res.results || res.data?.results || res.data || []
    versionOptions.value = products.map(p => ({
      id: `p-${p.id}`, name: p.name, children: (p.projects || []).map(pr => ({
        id: `pr-${pr.id}`, name: pr.name, children: (pr.versions || []).map(v => ({
          id: v.id, name: v.name
        }))
      }))
    }))
  } catch (e) {
    versionOptions.value = []
  }
}

const loadAutomationTasks = async () => {
  try {
    const res = await getAutoTaskList({ page_size: 100 })
    const d = res.data || res
    automationTasks.value = d.results || []
  } catch (e) {
    automationTasks.value = []
  }
}

const loadTestPlans = async () => {
  loading.value = true
  try {
    const params = {
      page: pagination.page, page_size: pagination.size
    }
    if (filters.search) params.search = filters.search
    if (filters.plan_mode) params.plan_mode = filters.plan_mode
    if (filters.status) params.status = filters.status
    if (Array.isArray(filters.versionPath) && filters.versionPath.length === 3) {
      params.version = filters.versionPath[2]
    }
    const res = await getTestPlanList(params)
    testPlans.value = res.data.results
    pagination.total = res.data.count
  } catch (error) {
    ElMessage.error('加载测试计划失败')
  } finally {
    loading.value = false
  }
}

const resetFilters = () => {
  Object.assign(filters, { search: '', plan_mode: '', status: '', versionPath: [] })
  pagination.page = 1
  loadTestPlans()
}

const showAddDialog = () => {
  isEdit.value = false
  Object.assign(form, {
    id: null, name: '', description: '', status: 'draft', plan_mode: 'manual',
    start_date: '', end_date: '', version: null, versionPath: []
  })
  dialogVisible.value = true
}

const handleEdit = (row) => {
  isEdit.value = true
  Object.assign(form, row, {
    versionPath: row.version ? [row.product_id, `pr-${row.project_id || 0}`, row.version] : []
  })
  dialogVisible.value = true
}

const handleSubmit = async () => {
  await formRef.value.validate()
  submitLoading.value = true
  try {
    const submitData = {
      name: form.name, description: form.description, status: form.status,
      plan_mode: form.plan_mode,
      start_date: form.start_date, end_date: form.end_date,
      version: Array.isArray(form.versionPath) && form.versionPath.length === 3
        ? form.versionPath[2] : form.version
    }
    if (isEdit.value) {
      await updateTestPlan(form.id, submitData)
      ElMessage.success('更新成功')
    } else {
      await createTestPlan(submitData)
      ElMessage.success('创建成功')
    }
    dialogVisible.value = false
    loadTestPlans()
  } catch (error) {
    const msg = error?.response?.data
    ElMessage.error(typeof msg === 'string' ? msg : (msg ? Object.values(msg).flat().join('; ') : '操作失败'))
  } finally {
    submitLoading.value = false
  }
}

const handleDelete = async (row) => {
  try {
    await ElMessageBox.confirm(`确定要删除计划 ${row.name} 吗？`, '提示', { type: 'warning' })
    await deleteTestPlan(row.id)
    ElMessage.success('删除成功')
    loadTestPlans()
  } catch (error) {
    if (error !== 'cancel') ElMessage.error('删除失败')
  }
}

const loadPlanStats = async (planId) => {
  try {
    const res = await getPlanStatistics(planId)
    planStats.value = res.data || res
  } catch (e) { planStats.value = null }
}

const handleView = async (row) => {
  try {
    const res = await getTestPlanDetail(row.id)
    currentPlan.value = res.data
    detailVisible.value = true
    loadPlanStats(row.id)
  } catch (error) {
    ElMessage.error('加载详情失败')
  }
}

// ------- 执行计划（分流） -------
const handleExecutePlan = async (row) => {
  await ElMessageBox.confirm(
    '执行计划：自动化用例将触发绑定的自动化任务（异步执行，可在详情中同步结果），手动用例请由测试人员逐条记录结果。继续？',
    '执行计划', { type: 'info' })
  try {
    const res = await executePlan(row.id)
    const d = res.data || res
    ElMessage.success(`已启动：触发${d.automation_triggered}个自动化任务，手动用例${d.manual_items}条待记录`)
    loadTestPlans()
    if (detailVisible.value && currentPlan.value.id === row.id) {
      handleView(currentPlan.value)
    }
  } catch (e) {
    ElMessage.error('执行失败')
  }
}

const refreshAutoResults = async () => {
  try {
    const res = await syncPlanResults(currentPlan.value.id)
    const d = res.data || res
    ElMessage.success(`已同步${d.synced}条（完成${d.completed}条）`)
    handleView(currentPlan.value)
  } catch (e) {
    ElMessage.error('同步失败')
  }
}

// ------- 报告 -------
const showReport = async () => {
  try {
    const res = await getPlanReport(currentPlan.value.id)
    planReport.value = res.data || res
    reportVisible.value = true
  } catch (e) {
    ElMessage.error('报告生成失败')
  }
}

// ------- 用例编排 -------
const showAddCaseDialog = () => {
  caseSearch.value = ''
  // 默认用例类型跟随计划的测试类型声明
  const mode = currentPlan.value.plan_mode || 'manual'
  addCaseForm.case_type = mode === 'automation' ? 'automation'
    : (mode === 'mixed' ? 'manual' : mode)
  addCaseForm.automation_task_id = null
  loadAvailableCases()
  loadAutomationTasks()
  addCaseVisible.value = true
}

const loadAvailableCases = async () => {
  try {
    const res = await getTestCaseList({ search: caseSearch.value, page_size: 100 })
    availableCases.value = res.data.results
  } catch (error) {
    ElMessage.error('加载用例失败')
  }
}

const handleCaseSelection = (selection) => {
  selectedCases.value = selection
}

const handleAddCases = async () => {
  if (selectedCases.value.length === 0) {
    ElMessage.warning('请选择用例')
    return
  }
  if (addCaseForm.case_type === 'automation' && !addCaseForm.automation_task_id) {
    ElMessage.warning('自动化用例必须选择绑定的自动化任务')
    return
  }
  addCaseLoading.value = true
  try {
    const payload = {
      test_case_ids: selectedCases.value.map(c => c.id),
      case_type: addCaseForm.case_type
    }
    if (addCaseForm.case_type === 'automation') {
      payload.automation_task_id = addCaseForm.automation_task_id
    }
    const res = await addCasesToPlan(currentPlan.value.id, payload)
    const d = res.data || res
    ElMessage.success(`添加${d.count}条用例`)
    addCaseVisible.value = false
    handleView(currentPlan.value)
  } catch (error) {
    const msg = error?.response?.data?.message
    ElMessage.error(msg || '添加失败')
  } finally {
    addCaseLoading.value = false
  }
}

const handleRemoveCase = async (row) => {
  try {
    await ElMessageBox.confirm(`确定要移除用例「${row.test_case_number}」吗？`, '提示', { type: 'warning' })
    await removeCaseFromPlan(currentPlan.value.id, row.test_case)
    ElMessage.success('移除成功')
    handleView(currentPlan.value)
  } catch (error) {
    if (error !== 'cancel') ElMessage.error('移除失败')
  }
}

// ------- 手动记录 -------
const handleExecute = (row) => {
  currentCase.value = row
  Object.assign(executeForm, {
    execution_status: row.execution_status === 'not_run' ? 'passed' : row.execution_status,
    actual_result: row.actual_result || ''
  })
  executeVisible.value = true
}

const handleExecuteSubmit = async () => {
  await executeFormRef.value.validate()
  executeLoading.value = true
  try {
    await executeCase(currentPlan.value.id, currentCase.value.test_case, executeForm)
    ElMessage.success('结果已记录')
    executeVisible.value = false
    handleView(currentPlan.value)
  } catch (error) {
    ElMessage.error('记录失败')
  } finally {
    executeLoading.value = false
  }
}

// ------- 展示辅助 -------
const planModeText = (mode) => (
  { manual: '手动测试', automation: '自动化测试', mixed: '手动+自动化' }[mode] || '手动测试')

const planModeTagType = (mode) => (
  { manual: 'primary', automation: 'danger', mixed: 'warning' }[mode] || 'primary')

const getStatusType = (status) => {
  const typeMap = { draft: 'info', active: 'warning', completed: 'success', cancelled: 'danger' }
  return typeMap[status] || 'info'
}

const getStatusText = (status) => {
  const textMap = { draft: '草稿', active: '进行中', completed: '已完成', cancelled: '已取消' }
  return textMap[status] || status
}

const getPriorityType = (priority) => {
  const typeMap = { P0: 'danger', P1: 'warning', P2: 'primary', P3: 'info' }
  return typeMap[priority] || 'info'
}

const getExecutionStatusType = (status) => {
  const typeMap = { not_run: 'info', running: 'primary', passed: 'success',
                    failed: 'danger', blocked: 'warning', skipped: 'info' }
  return typeMap[status] || 'info'
}

const getExecutionStatusText = (status) => {
  const textMap = { not_run: '未执行', running: '执行中', passed: '通过',
                    failed: '失败', blocked: '阻塞', skipped: '跳过' }
  return textMap[status] || status
}

onMounted(() => {
  loadTestPlans()
  loadVersionOptions()
})
</script>

<style scoped>
.testplans-page {
  padding: 20px;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
</style>

.filter-form {
  margin-bottom: 16px;
}
