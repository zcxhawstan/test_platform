<template>
  <el-container class="main-layout">
    <el-aside width="200px">
      <div class="logo">
        <h3>测试平台</h3>
      </div>
      <el-menu
        :default-active="activeMenu"
        router
        background-color="transparent"
        text-color="#cbd5e1"
        active-text-color="#ffffff"
      >
        <el-menu-item index="/dashboard">
          <el-icon><ElIcons.HomeFilled /></el-icon>
          <span>仪表盘</span>
        </el-menu-item>
        
        <el-menu-item index="/users">
          <el-icon><ElIcons.User /></el-icon>
          <span>用户管理</span>
        </el-menu-item>

        <el-menu-item index="/products">
          <el-icon><ElIcons.Platform /></el-icon>
          <span>产品项目</span>
        </el-menu-item>

        <el-menu-item index="/testcases">
          <el-icon><ElIcons.Document /></el-icon>
          <span>测试用例</span>
        </el-menu-item>

        <el-menu-item index="/testplans">
          <el-icon><ElIcons.Calendar /></el-icon>
          <span>测试计划</span>
        </el-menu-item>

        <el-menu-item index="/modules">
          <el-icon><ElIcons.Grid /></el-icon>
          <span>模块配置</span>
        </el-menu-item>

        <el-menu-item index="/defects">
          <el-icon><ElIcons.Warning /></el-icon>
          <span>缺陷管理</span>
        </el-menu-item>
        
        <el-menu-item index="/apitest">
          <el-icon><ElIcons.Connection /></el-icon>
          <span>接口测试</span>
        </el-menu-item>
        

        
        <el-menu-item index="/logs">
          <el-icon><ElIcons.DocumentCopy /></el-icon>
          <span>日志管理</span>
        </el-menu-item>
        
        <el-sub-menu index="/automation">
          <template #title>
            <el-icon><ElIcons.Document /></el-icon>
            <span>自动化测试</span>
          </template>
          <el-menu-item index="/automation/tasks">
            <el-icon><ElIcons.Calendar /></el-icon>
            <span>自动化任务</span>
          </el-menu-item>
          <el-menu-item index="/automation/environments">
            <el-icon><ElIcons.Setting /></el-icon>
            <span>环境配置</span>
          </el-menu-item>
          <el-menu-item index="/automation/executions">
            <el-icon><ElIcons.DocumentCopy /></el-icon>
            <span>执行历史</span>
          </el-menu-item>
          <el-menu-item index="/automation/webhooks">
            <el-icon><ElIcons.Link /></el-icon>
            <span>Webhook配置</span>
          </el-menu-item>
        </el-sub-menu>
      </el-menu>
    </el-aside>
    
    <el-container>
      <el-header>
        <div class="header-content">
          <el-breadcrumb separator="/">
            <el-breadcrumb-item :to="{ path: '/' }">首页</el-breadcrumb-item>
            <el-breadcrumb-item>{{ currentTitle }}</el-breadcrumb-item>
          </el-breadcrumb>
          
          <div class="user-info">
            <el-dropdown>
              <span class="el-dropdown-link">
                <el-icon><User /></el-icon>
                {{ userStore.username }}
                <el-icon class="el-icon--right"><arrow-down /></el-icon>
              </span>
              <template #dropdown>
                <el-dropdown-menu>
                  <el-dropdown-item @click="handleLogout">退出登录</el-dropdown-item>
                </el-dropdown-menu>
              </template>
            </el-dropdown>
          </div>
        </div>
      </el-header>
      
      <el-main>
        <router-view />
      </el-main>
    </el-container>
  </el-container>
</template>

<script setup>
import { computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useUserStore } from '@/stores/user'
import { ElMessage, ElMessageBox } from 'element-plus'
import * as ElIcons from '@element-plus/icons-vue'

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()

const activeMenu = computed(() => route.path)
const currentTitle = computed(() => route.meta.title || '仪表盘')

onMounted(async () => {
  console.log('用户存储状态:', userStore.$state)
  console.log('localStorage中的用户信息:', JSON.parse(localStorage.getItem('user')))
  console.log('localStorage中的token:', localStorage.getItem('token'))
  // 验证token是否有效
  await userStore.validateToken()
  console.log('验证token后用户存储状态:', userStore.$state)
})

const handleLogout = async () => {
  try {
    await ElMessageBox.confirm('确定要退出登录吗？', '提示', {
      confirmButtonText: '确定',
      cancelButtonText: '取消',
      type: 'warning'
    })
    await userStore.logout()
    ElMessage.success('退出成功')
    router.push('/login')
  } catch (error) {
    if (error !== 'cancel') {
      ElMessage.error('退出失败')
    }
  }
}
</script>

<style scoped>
.main-layout {
  height: 100%;
}

.el-aside {
  background: rgba(30, 41, 59, 0.72);
  -webkit-backdrop-filter: blur(16px) saturate(160%);
  backdrop-filter: blur(16px) saturate(160%);
  border-right: 1px solid rgba(255, 255, 255, 0.12);
  overflow-x: hidden;
}

/* 菜单项风格：透明底 + 玻璃高亮 */
.el-aside :deep(.el-menu) {
  background: transparent;
  border-right: none;
}

.el-aside :deep(.el-menu-item),
.el-aside :deep(.el-sub-menu__title) {
  margin: 2px 8px;
  border-radius: 10px;
  transition: background-color 0.2s, color 0.2s;
}

.el-aside :deep(.el-menu-item:hover),
.el-aside :deep(.el-sub-menu__title:hover) {
  background: rgba(255, 255, 255, 0.10);
  color: #ffffff;
}

.el-aside :deep(.el-menu-item.is-active) {
  background: rgba(255, 255, 255, 0.16);
  color: #ffffff;
  box-shadow: inset 0 0 0 1px rgba(255, 255, 255, 0.18);
}

.el-aside :deep(.el-sub-menu .el-menu) {
  background: transparent;
}

.logo {
  height: 50px;
  line-height: 50px;
  text-align: center;
  color: #fff;
  background: rgba(15, 23, 42, 0.35);
  border-bottom: 1px solid rgba(255, 255, 255, 0.1);
}

.logo h3 {
  margin: 0;
  font-size: 18px;
}

.el-header {
  background: rgba(255, 255, 255, 0.62);
  -webkit-backdrop-filter: blur(16px) saturate(160%);
  backdrop-filter: blur(16px) saturate(160%);
  border-bottom: 1px solid rgba(255, 255, 255, 0.5);
  box-shadow: 0 2px 12px rgba(15, 23, 42, 0.06);
  display: flex;
  align-items: center;
  padding: 0 20px;
}

.header-content {
  width: 100%;
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.user-info {
  cursor: pointer;
}

.el-dropdown-link {
  display: flex;
  align-items: center;
  gap: 5px;
}

.el-main {
  background: transparent;
  padding: 20px;
}
</style>
