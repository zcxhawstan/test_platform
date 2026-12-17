import axios from 'axios'
import { ElMessage } from 'element-plus'
import { useUserStore } from '@/stores/user'

const request = axios.create({
  baseURL: '',
  timeout: 30000
})

request.interceptors.request.use(
  config => {
    // 从localStorage直接获取token，避免pinia上下文问题
    const token = localStorage.getItem('token')
    // 只有当token存在且不为空时，才添加Authorization头
    if (token && token.trim()) {
      config.headers.Authorization = `Token ${token}`
    } else {
      // 如果token不存在，删除Authorization头
      delete config.headers.Authorization
    }
    return config
  },
  error => {
    return Promise.reject(error)
  }
)

request.interceptors.response.use(
  response => {
    // 检查是否是文件下载响应
    if (response.config.responseType === 'blob' || response.headers['content-type'] && response.headers['content-type'].includes('application/zip')) {
      // 文件下载响应直接返回
      return response.data
    }
    
    const res = response.data
    // 检查是否是标准的REST framework分页响应
    if (res && Object.prototype.hasOwnProperty.call(res, 'count') && Object.prototype.hasOwnProperty.call(res, 'results')) {
      // 分页响应直接返回
      return res
    }
    // 业务错误仅针对信封格式（带code字段）且code非200/201：
    // 204空体（如webhook配置删除走DRF默认destroy）和原始非信封响应没有code字段，原样透传
    if (res && Object.prototype.hasOwnProperty.call(res, 'code') && res.code !== 200 && res.code !== 201) {
      ElMessage.error(res.message || '请求失败')
      return Promise.reject(new Error(res.message || '请求失败'))
    }
    return res
  },
  error => {
    if (error.response) {
      const { status, data } = error.response
      if (status === 401) {
        useUserStore().clearSession()
        window.location.href = '/login'
      } else {
        ElMessage.error(data?.message || data?.detail || '请求失败')
      }
    } else if (error.request) {
      ElMessage.error('请求超时或网络错误')
    } else {
      console.error('请求配置错误:', error.message)
      ElMessage.error('网络错误')
    }
    return Promise.reject(error)
  }
)

export default request
