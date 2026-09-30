<template>
  <div class="products-page">
    <el-card>
      <template #header>
        <div class="card-header">
          <span>产品项目管理</span>
          <el-button type="primary" @click="showAddProduct">新增产品</el-button>
        </div>
      </template>

      <el-alert type="info" :closable="false" style="margin-bottom: 16px">
        <template #title>层级结构：产品 → 子项目 → 子版本。点击版本行查看与关联测试用例。</template>
      </el-alert>

      <!-- 产品/项目/版本 树 -->
      <el-table :data="tree" v-loading="loading" border row-key="id"
                default-expand-all :tree-props="{children: 'children', hasChildren: 'hasChildren'}">
        <el-table-column label="名称" min-width="320" tree>
          <template #default="{ row }">
            <el-icon v-if="row.level==='product'" color="#4472C4"><ElIcons.Platform /></el-icon>
            <el-icon v-else-if="row.level==='project'" color="#67C23A"><ElIcons.Folder /></el-icon>
            <el-icon v-else color="#E6A23C"><ElIcons.CollectionTag /></el-icon>
            <span style="margin-left: 6px; font-weight: 600">{{ row.name }}</span>
            <el-tag v-if="row.code" size="small" style="margin-left: 8px">{{ row.code }}</el-tag>
            <el-tag v-if="row.status" size="small" :type="statusType(row.level, row.status)" style="margin-left: 8px">
              {{ statusText(row.level, row.status) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="类型" width="90" align="center">
          <template #default="{ row }">
            <el-tag size="small" :type="{product:'primary', project:'success', version:'warning'}[row.level]">
              {{ {product:'产品', project:'项目', version:'版本'}[row.level] }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="创建人" width="100" prop="owner" />
        <el-table-column label="创建时间" width="160">
          <template #default="{ row }">
            <span style="font-size: 12px; color: #909399">{{ formatDateTime(row.created_at) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="280" align="center">
          <template #default="{ row }">
            <el-button v-if="row.level==='product'" type="success" size="small" @click="showAddProject(row)">+项目</el-button>
            <el-button v-if="row.level==='project'" type="warning" size="small" @click="showAddVersion(row)">+版本</el-button>
            <el-button v-if="row.level==='version'" type="primary" size="small" @click="openVersionCases(row)">关联用例</el-button>
            <el-button type="primary" size="small" plain @click="handleEdit(row)">编辑</el-button>
            <el-button type="danger" size="small" plain @click="handleDelete(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <!-- 产品对话框 -->
    <el-dialog v-model="productDialog" :title="isEdit ? '编辑产品' : '新增产品'" width="520px">
      <el-form ref="productFormRef" :model="productForm" :rules="productRules" label-width="90px">
        <el-form-item label="产品名称" prop="name">
          <el-input v-model="productForm.name" placeholder="如：智算卡A100" />
        </el-form-item>
        <el-form-item label="产品编码" prop="code">
          <el-input v-model="productForm.code" placeholder="如：GPU-A100" />
        </el-form-item>
        <el-form-item label="状态">
          <el-select v-model="productForm.status" style="width: 100%">
            <el-option label="进行中" value="active" />
            <el-option label="维护中" value="maintenance" />
            <el-option label="已停产" value="eol" />
          </el-select>
        </el-form-item>
        <el-form-item label="描述">
          <el-input v-model="productForm.description" type="textarea" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="productDialog = false">取消</el-button>
        <el-button type="primary" @click="submitProduct">确定</el-button>
      </template>
    </el-dialog>

    <!-- 项目对话框 -->
    <el-dialog v-model="projectDialog" :title="isEdit ? '编辑项目' : `新增项目（${parentProduct?.name || ''}）`" width="520px">
      <el-form ref="projectFormRef" :model="projectForm" :rules="nameRequired" label-width="90px">
        <el-form-item label="项目名称" prop="name">
          <el-input v-model="projectForm.name" placeholder="如：PCIe链路" />
        </el-form-item>
        <el-form-item label="状态">
          <el-select v-model="projectForm.status" style="width: 100%">
            <el-option label="进行中" value="active" />
            <el-option label="已暂停" value="suspended" />
            <el-option label="已完成" value="completed" />
          </el-select>
        </el-form-item>
        <el-form-item label="描述">
          <el-input v-model="projectForm.description" type="textarea" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="projectDialog = false">取消</el-button>
        <el-button type="primary" @click="submitProject">确定</el-button>
      </template>
    </el-dialog>

    <!-- 版本对话框 -->
    <el-dialog v-model="versionDialog" :title="isEdit ? '编辑版本' : `新增版本（${parentProject?.name || ''}）`" width="520px">
      <el-form ref="versionFormRef" :model="versionForm" :rules="nameRequired" label-width="110px">
        <el-form-item label="版本号" prop="name">
          <el-input v-model="versionForm.name" placeholder="如：V1.0、V2.3-RC1" />
        </el-form-item>
        <el-form-item label="状态">
          <el-select v-model="versionForm.status" style="width: 100%">
            <el-option label="规划中" value="planning" />
            <el-option label="测试中" value="testing" />
            <el-option label="已发布" value="released" />
            <el-option label="已归档" value="archived" />
          </el-select>
        </el-form-item>
        <el-form-item label="计划发布日期">
          <el-date-picker v-model="versionForm.release_date" type="date" value-format="YYYY-MM-DD" style="width: 100%" />
        </el-form-item>
        <el-form-item label="版本说明">
          <el-input v-model="versionForm.description" type="textarea" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="versionDialog = false">取消</el-button>
        <el-button type="primary" @click="submitVersion">确定</el-button>
      </template>
    </el-dialog>

    <!-- 版本用例关联 -->
    <el-dialog v-model="caseDialog" :title="`版本用例关联 - ${currentVersion?.product_name || ''} / ${currentVersion?.project_name || ''} / ${currentVersion?.name || ''}`" width="900px">
      <div style="margin-bottom: 12px; display: flex; gap: 10px; align-items: center">
        <el-button type="primary" size="small" @click="showBindDialog">关联用例</el-button>
        <span v-if="caseStats" style="font-size: 13px; color: #606266">
          用例 {{ caseStats.total }} 条：未执行 {{ caseStats.not_run }} / 通过 {{ caseStats.passed }} /
          失败 {{ caseStats.failed }} / 阻塞 {{ caseStats.blocked }}
        </span>
      </div>
      <el-table :data="versionCases" v-loading="caseLoading" border size="small">
        <el-table-column label="用例编号" width="140">
          <template #default="{ row }">
            <span style="font-family: monospace">{{ row.case_number }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="case_title" label="用例名称" min-width="180" show-overflow-tooltip />
        <el-table-column prop="case_module" label="模块" width="100" />
        <el-table-column label="优先级" width="80" align="center">
          <template #default="{ row }">
            <el-tag size="small" :type="{critical:'danger',high:'warning',medium:'',low:'info'}[row.case_priority]">
              {{ row.case_priority }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="执行状态" width="120" align="center">
          <template #default="{ row }">
            <el-select :model-value="row.execution_status" size="small"
                       @change="(v) => changeCaseStatus(row, v)">
              <el-option label="未执行" value="not_run" />
              <el-option label="通过" value="passed" />
              <el-option label="失败" value="failed" />
              <el-option label="阻塞" value="blocked" />
            </el-select>
          </template>
        </el-table-column>
        <el-table-column prop="added_by_name" label="添加人" width="90" />
        <el-table-column label="操作" width="90" align="center">
          <template #default="{ row }">
            <el-button type="danger" size="small" plain @click="handleUnbind(row)">解绑</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-dialog>

    <!-- 选择用例 -->
    <el-dialog v-model="bindDialog" title="选择要关联的用例" width="640px">
      <el-input v-model="caseSearch" placeholder="按编号/名称搜索" clearable
                style="margin-bottom: 10px" @change="loadCaseOptions" />
      <el-table :data="caseOptions" v-loading="caseOptionLoading" border size="small"
                height="360" @selection-change="onCaseSelection">
        <el-table-column type="selection" width="45" />
        <el-table-column label="用例编号" width="140">
          <template #default="{ row }">
            <span style="font-family: monospace">{{ row.case_number }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="title" label="用例名称" min-width="200" show-overflow-tooltip />
        <el-table-column prop="module" label="模块" width="110" />
      </el-table>
      <template #footer>
        <el-button @click="bindDialog = false">取消</el-button>
        <el-button type="primary" :disabled="!selectedCaseIds.length" @click="submitBind">
          关联选中（{{ selectedCaseIds.length }}）
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import * as ElIcons from '@element-plus/icons-vue'
import {
  getProductTree, createProduct, updateProduct, deleteProduct,
  createProject, updateProject, deleteProject,
  createVersion, updateVersion, deleteVersion,
  getVersionCases, bindVersionCases, unbindVersionCase,
  updateVersionCaseStatus, getVersionCaseStatistics,
  getTestCaseOptions
} from '@/api/products'

const loading = ref(false)
const tree = ref([])
const isEdit = ref(false)
const parentProduct = ref(null)
const parentProject = ref(null)
const currentVersion = ref(null)

// 对话框
const productDialog = ref(false)
const projectDialog = ref(false)
const versionDialog = ref(false)
const caseDialog = ref(false)
const bindDialog = ref(false)

const productForm = reactive({ id: null, name: '', code: '', status: 'active', description: '' })
const projectForm = reactive({ id: null, product: null, name: '', status: 'active', description: '' })
const versionForm = reactive({ id: null, project: null, name: '', status: 'planning', release_date: null, description: '' })

const productRules = {
  name: [{ required: true, message: '请输入产品名称', trigger: 'blur' }],
  code: [{ required: true, message: '请输入产品编码', trigger: 'blur' }]
}
const nameRequired = { name: [{ required: true, message: '必填', trigger: 'blur' }] }

// 版本用例
const versionCases = ref([])
const caseLoading = ref(false)
const caseStats = ref(null)
const caseOptions = ref([])
const caseOptionLoading = ref(false)
const caseSearch = ref('')
const selectedCaseIds = ref([])

const statusTextMap = {
  product: { active: '进行中', maintenance: '维护中', eol: '已停产' },
  project: { active: '进行中', suspended: '已暂停', completed: '已完成' },
  version: { planning: '规划中', testing: '测试中', released: '已发布', archived: '已归档' }
}
const statusText = (level, s) => statusTextMap[level]?.[s] || s
const statusType = (level, s) => (
  { product: { active: 'success', maintenance: 'warning', eol: 'info' },
    project: { active: 'success', suspended: 'warning', completed: 'info' },
    version: { planning: 'info', testing: 'primary', released: 'success', archived: 'info' } }[level]?.[s] || 'info')

const formatDateTime = (dt) => dt ? new Date(dt).toLocaleString('zh-CN', { hour12: false }) : '-'

// 树：产品→项目→版本 拉平为三行层级
const loadTree = async () => {
  loading.value = true
  try {
    const res = await getProductTree()
    const products = res.results || res.data?.results || res.data || []
    const rows = []
    for (const p of products) {
      rows.push({ id: `p-${p.id}`, real_id: p.id, level: 'product', name: p.name, code: p.code,
                  status: p.status, owner: p.created_by_name, created_at: p.created_at, children: [] })
      const productRow = rows[rows.length - 1]
      for (const pr of (p.projects || [])) {
        rows.push({ id: `pr-${pr.id}`, real_id: pr.id, product_id: p.id, level: 'project', name: pr.name,
                    status: pr.status, owner: pr.owner_name || '', created_at: null, children: [] })
        const projectRow = rows[rows.length - 1]
        productRow.children.push(projectRow)
        for (const v of (pr.versions || [])) {
          projectRow.children.push({
            id: `v-${v.id}`, real_id: v.id, project_id: pr.id, product_id: p.id,
            level: 'version', name: v.name, status: v.status,
            owner: `${v.case_count}用例`, created_at: v.release_date,
            product_name: p.name, project_name: pr.name })
        }
      }
    }
    tree.value = rows.filter(r => r.level === 'product')
  } catch (e) {
    ElMessage.error('加载产品树失败')
  } finally {
    loading.value = false
  }
}

// ------- 产品 -------
const showAddProduct = () => {
  isEdit.value = false
  Object.assign(productForm, { id: null, name: '', code: '', status: 'active', description: '' })
  productDialog.value = true
}

const submitProduct = async () => {
  try {
    if (isEdit.value) {
      await updateProduct(productForm.id, productForm)
      ElMessage.success('产品已更新')
    } else {
      await createProduct(productForm)
      ElMessage.success('产品已创建')
    }
    productDialog.value = false
    loadTree()
  } catch (e) {
    const msg = e?.response?.data
    ElMessage.error(typeof msg === 'string' ? msg : (msg ? Object.values(msg).flat().join('; ') : '保存失败'))
  }
}

// ------- 跨层级编辑/删除入口 -------
const handleEdit = (row) => {
  if (row.level === 'product') {
    isEdit.value = true
    Object.assign(productForm, { id: row.real_id, name: row.name, code: row.code,
                                 status: row.status, description: '' })
    productDialog.value = true
  } else if (row.level === 'project') {
    isEdit.value = true
    parentProduct.value = { id: row.product_id, name: '' }
    Object.assign(projectForm, { id: row.real_id, product: row.product_id, name: row.name,
                                 status: row.status, description: '' })
    projectDialog.value = true
  } else {
    isEdit.value = true
    parentProject.value = { name: row.project_name }
    Object.assign(versionForm, { id: row.real_id, project: row.project_id, name: row.name,
                                 status: row.status, release_date: row.created_at, description: '' })
    versionDialog.value = true
  }
}

const handleDelete = async (row) => {
  const labels = { product: '产品', project: '项目', version: '版本' }
  const hint = { product: '其下所有项目/版本/用例关联将一并删除',
                project: '其下所有版本/用例关联将一并删除',
                version: '版本下的用例关联将一并删除' }
  await ElMessageBox.confirm(`确定删除${labels[row.level]}「${row.name}」？${hint[row.level]}`, '确认删除', { type: 'warning' })
  try {
    if (row.level === 'product') await deleteProduct(row.real_id)
    else if (row.level === 'project') await deleteProject(row.real_id)
    else await deleteVersion(row.real_id)
    ElMessage.success('已删除')
    loadTree()
  } catch (e) {
    ElMessage.error('删除失败')
  }
}

// ------- 项目 -------
const showAddProject = (productRow) => {
  isEdit.value = false
  parentProduct.value = productRow
  Object.assign(projectForm, { id: null, product: productRow.real_id, name: '', status: 'active', description: '' })
  projectDialog.value = true
}

const submitProject = async () => {
  try {
    if (isEdit.value) {
      await updateProject(projectForm.id, projectForm)
      ElMessage.success('项目已更新')
    } else {
      await createProject(projectForm)
      ElMessage.success('项目已创建')
    }
    projectDialog.value = false
    loadTree()
  } catch (e) {
    const msg = e?.response?.data
    ElMessage.error(typeof msg === 'string' ? msg : (msg ? Object.values(msg).flat().join('; ') : '保存失败'))
  }
}

// ------- 版本 -------
const showAddVersion = (projectRow) => {
  isEdit.value = false
  parentProject.value = projectRow
  Object.assign(versionForm, { id: null, project: projectRow.real_id, name: '',
                               status: 'planning', release_date: null, description: '' })
  versionDialog.value = true
}

const submitVersion = async () => {
  try {
    if (isEdit.value) {
      await updateVersion(versionForm.id, versionForm)
      ElMessage.success('版本已更新')
    } else {
      await createVersion(versionForm)
      ElMessage.success('版本已创建')
    }
    versionDialog.value = false
    loadTree()
  } catch (e) {
    const msg = e?.response?.data
    ElMessage.error(typeof msg === 'string' ? msg : (msg ? Object.values(msg).flat().join('; ') : '保存失败'))
  }
}

// ------- 版本用例 -------
const openVersionCases = async (row) => {
  currentVersion.value = row
  caseDialog.value = true
  await loadVersionCases()
}

const loadVersionCases = async () => {
  caseLoading.value = true
  try {
    const res = await getVersionCases(currentVersion.value.real_id)
    versionCases.value = res.data || res
    const stats = await getVersionCaseStatistics(currentVersion.value.real_id)
    caseStats.value = stats.data || stats
  } catch (e) {
    ElMessage.error('加载用例关联失败')
  } finally {
    caseLoading.value = false
  }
}

const showBindDialog = async () => {
  bindDialog.value = true
  selectedCaseIds.value = []
  await loadCaseOptions()
}

const loadCaseOptions = async () => {
  caseOptionLoading.value = true
  try {
    const res = await getTestCaseOptions({ page_size: 100, search: caseSearch.value })
    const d = res.data || res
    caseOptions.value = d.results || []
  } catch (e) {
    caseOptions.value = []
  } finally {
    caseOptionLoading.value = false
  }
}

const onCaseSelection = (selection) => {
  selectedCaseIds.value = selection.map(s => s.id)
}

const submitBind = async () => {
  try {
    const res = await bindVersionCases(currentVersion.value.real_id, selectedCaseIds.value)
    const d = res.data || res
    ElMessage.success(`新增关联${d.created}条` + (d.skipped ? `，跳过已存在${d.skipped}条` : ''))
    bindDialog.value = false
    loadVersionCases()
  } catch (e) {
    ElMessage.error('关联失败')
  }
}

const changeCaseStatus = async (row, status) => {
  try {
    await updateVersionCaseStatus(currentVersion.value.real_id, row.id, status)
    row.execution_status = status
    const stats = await getVersionCaseStatistics(currentVersion.value.real_id)
    caseStats.value = stats.data || stats
  } catch (e) {
    ElMessage.error('状态更新失败')
  }
}

const handleUnbind = async (row) => {
  await ElMessageBox.confirm(`解除用例「${row.case_number}」与该版本的关联？`, '确认', { type: 'warning' })
  try {
    await unbindVersionCase(currentVersion.value.real_id, row.id)
    ElMessage.success('已解除关联')
    loadVersionCases()
  } catch (e) {
    ElMessage.error('解绑失败')
  }
}

onMounted(() => {
  loadTree()
})
</script>

<style scoped>
.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
</style>
