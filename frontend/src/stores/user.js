import { defineStore } from 'pinia'
import { login as loginApi, logout as logoutApi, getProfile, register as registerApi } from '@/api/auth'
import router from '@/router'

export const useUserStore = defineStore('user', {
  state: () => ({
    token: localStorage.getItem('token') || '',
    user: JSON.parse(localStorage.getItem('user') || '{}')
  }),
  
  getters: {
    isLoggedIn: (state) => !!state.token,
    username: (state) => state.user.username || '',
    role: (state) => state.user.role || ''
  },
  
  actions: {
    async login(credentials) {
      const res = await loginApi(credentials)
      this.token = res.data.token
      this.user = res.data.user
      localStorage.setItem('token', this.token)
      localStorage.setItem('user', JSON.stringify(this.user))
      return res
    },

    async register(credentials) {
      const res = await registerApi(credentials)
      return res
    },
    
    clearSession() {
      this.token = ''
      this.user = {}
      localStorage.removeItem('token')
      localStorage.removeItem('user')
    },

    async logout() {
      try {
        await logoutApi()
      } finally {
        this.clearSession()
      }
    },
    
    async fetchProfile() {
      const res = await getProfile()
      this.user = res.data
      localStorage.setItem('user', JSON.stringify(this.user))
      return res
    },

    async validateToken() {
      if (!this.token) {
        return false
      }

      try {
        await this.fetchProfile()
        return true
      } catch (error) {
        // 401=token失效，清除登录状态；网络错误不误杀本地会话
        if (error.response && error.response.status === 401) {
          this.clearSession()
          await router.replace('/login')
        }
        return false
      }
    }
  }
})
