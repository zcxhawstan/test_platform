import { createRouter, createWebHistory } from 'vue-router'
import { useUserStore } from '@/stores/user'
import { ElMessage } from 'element-plus'

const routes = [
  {
    path: '/login',
    name: 'Login',
    component: () => import('@/views/Login.vue'),
    meta: { requiresAuth: false }
  },
  {
    path: '/',
    component: () => import('@/layouts/MainLayout.vue'),
    meta: { requiresAuth: true },
    children: [
      {
        path: '',
        redirect: '/dashboard'
      },
      {
        path: 'dashboard',
        name: 'Dashboard',
        component: () => import('@/views/Dashboard.vue'),
        meta: { title: '仪表盘' }
      },
      {
        path: 'users',
        name: 'Users',
        component: () => import('@/views/Users.vue'),
        meta: { title: '用户管理' }
      },
      {
        path: 'testcases',
        name: 'TestCases',
        component: () => import('@/views/TestCases.vue'),
        meta: { title: '测试用例' }
      },
      {
        path: 'testplans',
        name: 'TestPlans',
        component: () => import('@/views/TestPlans.vue'),
        meta: { title: '测试计划' }
      },
      {
        path: 'modules',
        name: 'Modules',
        component: () => import('@/views/Modules.vue'),
        meta: { title: '模块配置' }
      },
      {
        path: 'products',
        name: 'Products',
        component: () => import('@/views/Products.vue'),
        meta: { title: '产品项目' }
      },
      {
        path: 'defects',
        name: 'Defects',
        component: () => import('@/views/Defects.vue'),
        meta: { title: '缺陷管理' }
      },
      {
        path: 'apitest',
        name: 'ApiTest',
        component: () => import('@/views/ApiTest.vue'),
        meta: { title: '接口测试' }
      },

      {
        path: 'logs',
        name: 'Logs',
        component: () => import('@/views/Logs.vue'),
        meta: { title: '日志管理' }
      },
      {
        path: 'automation/tasks',
        name: 'AutomationTasks',
        component: () => import('@/views/AutomationTasks.vue'),
        meta: { title: '自动化任务' }
      },
      {
        path: 'automation/environments',
        name: 'AutomationEnvironments',
        component: () => import('@/views/AutomationEnvironments.vue'),
        meta: { title: '环境配置' }
      },
      {
        path: 'automation/executions',
        name: 'AutomationExecutions',
        component: () => import('@/views/AutomationExecutions.vue'),
        meta: { title: '执行历史' }
      },
      {
        path: 'automation/webhooks',
        name: 'AutomationWebhooks',
        component: () => import('@/views/AutomationWebhooks.vue'),
        meta: { title: 'Webhook配置' }
      }
    ]
  }
]

const router = createRouter({
  history: createWebHistory(),
  routes
})

router.beforeEach((to, from, next) => {
  const userStore = useUserStore()

  if (to.meta.requiresAuth && !userStore.token) {
    next('/login')
  } else if (to.path === '/login' && userStore.token) {
    next('/')
  } else if (to.path === '/users') {
    // 检查用户是否为管理员
    const user = JSON.parse(localStorage.getItem('user') || '{}')
    if (user.role !== 'admin') {
      ElMessage.error('您没有访问该页面的权限')
      next('/')
    } else {
      next()
    }
  } else {
    next()
  }
})

export default router
