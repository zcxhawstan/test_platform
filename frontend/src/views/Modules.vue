<template>
  <div class="modules-page">
    <el-card>
      <template #header>
        <div class="card-header">
          <span>基础配置：测试模块字典</span>
          <el-button type="primary" @click="showAddDialog" v-if="isAdmin">新增模块</el-button>
        </div>
      </template>

      <el-alert type="info" :closable="false" style="margin-bottom: 16px">
        <template #title>
          模块是全平台统一口径：测试用例、缺陷管理的"所属模块"均从此字典选择；
          模块编码用于自动分配用例编号（test_&lt;编码&gt;_001.py）。停用的模块不再出现在下拉中，但不影响历史数据。
        </template>
      </el-alert>

      <el-table :data="modules" v-loading="loading" border>
        <el-table-column prop="sort_order" label="排序" width="70" align="center" />
        <el-table-column prop="name" label="模块名称" min-width="140" />
        <el-table-column prop="code" label="模块编码" width="130">
          <template #default="{ row }">
            <span style="font-family: monospace">{{ row.code }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="description" label="描述" min-width="180" show-overflow-tooltip />
        <el-table-column label="状态" width="80" align="center">
          <template #default="{ row }">
            <el-tag :type="row.enabled ? 'success' : 'info'" size="small">
              {{ row.enabled ? '启用' : '停用' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="关联" width="130" align="center">
          <template #default="{ row }">
            <span style="font-size: 12px">用例 {{ row.case_count }} / 缺陷 {{ row.defect_count }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="created_by_name" label="创建人" width="90" />
        <el-table-column label="操作" width="200" align="center">
          <template #default="{ row }">
            <template v-if="isAdmin">
              <el-button type="primary" size="small" @click="handleEdit(row)">编辑</el-button>
              <el-button size="small" @click="toggleEnabled(row)">{{ row.enabled ? '停用' : '启用' }}</el-button>
              <el-button type="danger" size="small" plain @click="handleDelete(row)">删除</el-button>
            </template>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-dialog v-model="dialogVisible" :title="isEdit ? '编辑模块' : '新增模块'" width="520px">
      <el-form ref="formRef" :model="form" :rules="rules" label-width="90px">
        <el-form-item label="模块名称" prop="name">
          <el-input v-model="form.name" placeholder="如：PCIE链路" />
        </el-form-item>
        <el-form-item label="模块编码" prop="code">
          <el-input v-model="form.code" placeholder="如 pcie_lane（小写字母/数字/下划线）" />
          <div class="form-tip">用于自动分配用例编号：test_&lt;编码&gt;_001.py</div>
        </el-form-item>
        <el-form-item label="排序">
          <el-input-number v-model="form.sort_order" :min="0" :max="9999" />
        </el-form-item>
        <el-form-item label="描述">
          <el-input v-model="form.description" type="textarea" :rows="2" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" @click="handleSubmit">确定</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { getModuleList, createModule, updateModule, deleteModule } from '@/api/testcase'

const loading = ref(false)
const dialogVisible = ref(false)
const isEdit = ref(false)
const formRef = ref()
const modules = ref([])

const isAdmin = computed(() => {
  const user = JSON.parse(localStorage.getItem('user') || '{}')
  return user.role === 'admin'
})

const form = reactive({ id: null, name: '', code: '', description: '', sort_order: 0 })

const rules = {
  name: [{ required: true, message: '请输入模块名称', trigger: 'blur' }],
  code: [
    { required: true, message: '请输入模块编码', trigger: 'blur' },
    { pattern: /^[a-z0-9_]+$/, message: '仅小写字母/数字/下划线', trigger: 'blur' }
  ]
}

const loadModules = async () => {
  loading.value = true
  try {
    const res = await getModuleList()
    modules.value = res.data || res
  } catch (e) {
    ElMessage.error('加载模块失败')
  } finally {
    loading.value = false
  }
}

const showAddDialog = () => {
  isEdit.value = false
  Object.assign(form, { id: null, name: '', code: '', description: '', sort_order: 0 })
  dialogVisible.value = true
}

const handleEdit = (row) => {
  isEdit.value = true
  Object.assign(form, { id: row.id, name: row.name, code: row.code,
                        description: row.description || '', sort_order: row.sort_order })
  dialogVisible.value = true
}

const handleSubmit = async () => {
  await formRef.value.validate()
  try {
    if (isEdit.value) {
      await updateModule(form.id, form)
      ElMessage.success('更新成功')
    } else {
      await createModule(form)
      ElMessage.success('创建成功')
    }
    dialogVisible.value = false
    loadModules()
  } catch (e) {
    const msg = e?.response?.data
    ElMessage.error(typeof msg === 'string' ? msg
      : (msg ? Object.values(msg).flat().join('; ') : '保存失败'))
  }
}

const toggleEnabled = async (row) => {
  try {
    await updateModule(row.id, { enabled: !row.enabled })
    row.enabled = !row.enabled
    ElMessage.success(row.enabled ? '已启用' : '已停用')
  } catch (e) {
    ElMessage.error('操作失败')
  }
}

const handleDelete = async (row) => {
  try {
    await ElMessageBox.confirm(
      `确定删除模块「${row.name}」？`, '确认删除', { type: 'warning' })
    const res = await deleteModule(row.id)
    ElMessage.success('已删除')
    loadModules()
  } catch (e) {
    if (e !== 'cancel') {
      const msg = e?.response?.data
      ElMessage.error(typeof msg === 'string' ? msg : '删除失败')
    }
  }
}

onMounted(() => {
  loadModules()
})
</script>

<style scoped>
.modules-page {
  padding: 20px;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.form-tip {
  font-size: 12px;
  color: #909399;
  margin-top: 4px;
}
</style>
