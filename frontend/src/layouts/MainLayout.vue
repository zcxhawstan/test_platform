<template>
  <el-container class="main-layout" :class="{ 'nav-open': navOpen }">
    <button v-if="navOpen" class="nav-backdrop" aria-label="关闭导航" @click="navOpen = false"></button>
    <el-aside width="220px" class="workspace-nav" id="workspace-nav">
      <div class="logo">
        <span class="logo-symbol" aria-hidden="true"><ElIcons.Cpu /></span>
        <div><h3>测试平台</h3><p>质量工作台</p></div>
      </div>
      <el-menu
        :default-active="activeMenu"
        router
        background-color="transparent"
        text-color="#aec4cf"
        active-text-color="#ffffff"
        @select="navOpen = false"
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
    
    <el-container class="workspace-body">
      <el-header class="workspace-header">
        <div class="header-content">
          <button class="nav-toggle" @click="navOpen = !navOpen" :aria-expanded="navOpen" aria-controls="workspace-nav" aria-label="切换导航"><ElIcons.Menu /></button>
          <el-breadcrumb separator="/">
            <el-breadcrumb-item :to="{ path: '/' }">首页</el-breadcrumb-item>
            <el-breadcrumb-item>{{ currentTitle }}</el-breadcrumb-item>
          </el-breadcrumb>
          
          <div class="user-info">
            <el-dropdown>
              <button class="el-dropdown-link" aria-label="用户菜单">
                <span class="user-avatar" aria-hidden="true">{{ userStore.username?.slice(0, 1).toUpperCase() }}</span>
                {{ userStore.username }}
                <el-icon class="el-icon--right"><ElIcons.ArrowDown /></el-icon>
              </button>
              <template #dropdown>
                <el-dropdown-menu>
                  <el-dropdown-item @click="handleLogout">退出登录</el-dropdown-item>
                </el-dropdown-menu>
              </template>
            </el-dropdown>
          </div>
        </div>
      </el-header>
      
      <el-main class="workspace-content">
        <router-view />
      </el-main>
    </el-container>
  </el-container>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useUserStore } from '@/stores/user'
import { ElMessage, ElMessageBox } from 'element-plus'
import * as ElIcons from '@element-plus/icons-vue'

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()
const navOpen = ref(false)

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
.main-layout { height: 100dvh; padding: 16px; gap: 16px; }
.workspace-nav {
  border-radius: 24px;
  background: linear-gradient(165deg, rgba(22, 53, 73, .97), rgba(30, 68, 85, .92));
  border: 1px solid rgba(255,255,255,.45);
  box-shadow: 0 18px 36px -24px #17364b, inset 0 1px 0 rgba(255,255,255,.2);
  backdrop-filter: blur(16px);
  overflow-x: hidden;
  flex-shrink: 0;
}
.logo { display: flex; gap: 12px; align-items: center; padding: 26px 22px 28px; color: #fff; }
.logo-symbol { display: grid; place-items: center; width: 38px; height: 38px; border-radius: 12px; background: rgba(172,221,237,.12); border: 1px solid rgba(195,229,241,.24); }
.logo-symbol svg { width: 24px; }
.logo h3 { font-size: 19px; font-weight: 700; letter-spacing: .04em; }
.logo p { font-size: 11px; margin-top: 2px; color: #adc5d1; letter-spacing: .12em; }
.workspace-nav :deep(.el-menu) { border: 0; background: transparent; }
.workspace-nav :deep(.el-menu-item), .workspace-nav :deep(.el-sub-menu__title) {
  height: 44px; line-height: 44px; margin: 4px 12px; border-radius: 10px; font-size: 14px;
  transition: background-color .18s, color .18s;
}
.workspace-nav :deep(.el-menu-item:hover), .workspace-nav :deep(.el-sub-menu__title:hover) { background: rgba(255,255,255,.07); color: #fff; }
.workspace-nav :deep(.el-menu-item.is-active) {
  background: linear-gradient(110deg, rgba(169,220,237,.23), rgba(169,220,237,.1));
  box-shadow: inset 3px 0 0 #95d9ec, inset 0 0 0 1px rgba(186,225,239,.16);
  color: #fff;
}
.workspace-nav :deep(.el-sub-menu .el-menu-item) { min-width: 0; padding-left: 32px !important; font-size: 13px; }
.workspace-body { min-width: 0; flex-direction: column; }
.workspace-header { padding: 0 16px; height: 64px; flex-shrink: 0; background: transparent; }
.header-content { width: 100%; height: 100%; display: flex; align-items: center; gap: 14px; }
.user-info { margin-left: auto; }
.el-dropdown-link { display: flex; gap: 10px; align-items: center; padding: 6px 12px 6px 6px; border: 1px solid rgba(255,255,255,.8); border-radius: 24px; background: rgba(255,255,255,.6); color: var(--ink-900); font: inherit; cursor: pointer; }
.user-avatar { width: 30px; height: 30px; display: grid; place-items: center; border-radius: 50%; background: #deedf3; color: #23617a; font-family: var(--font-display); font-weight: 700; }
.workspace-content { min-width: 0; padding: 12px 16px 24px; }
.nav-toggle { display: none; width: 36px; height: 36px; padding: 8px; border: 1px solid #c8d9e1; border-radius: 10px; background: #f4f8fa; color: #17364b; cursor: pointer; }
.nav-backdrop { display: none; }
@media (max-width: 760px) {
  .main-layout { padding: 0; gap: 0; }
  .workspace-header { padding: 0 16px; }
  .workspace-content { padding: 8px 16px 24px; }
  .nav-toggle { display: block; flex-shrink: 0; }
  .workspace-nav { display: none; }
  .nav-open .workspace-nav { display: block; position: fixed; top: 76px; bottom: 12px; left: 12px; z-index: 1001; }
  .nav-backdrop { display: block; position: fixed; inset: 64px 0 0; background: rgba(16,44,61,.3); border: 0; z-index: 1000; }
  .header-content :deep(.el-breadcrumb) { font-size: 12px; }
}
</style>
