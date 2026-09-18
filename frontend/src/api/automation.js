import request from '@/utils/request'

// 环境配置相关API
export const getEnvironmentList = (params) => {
  return request({
    url: '/api/automation/environments/',
    method: 'get',
    params
  })
}

export const createEnvironment = (data) => {
  return request({
    url: '/api/automation/environments/',
    method: 'post',
    data
  })
}

export const updateEnvironment = (id, data) => {
  return request({
    url: `/api/automation/environments/${id}/`,
    method: 'put',
    data
  })
}

export const deleteEnvironment = (id) => {
  return request({
    url: `/api/automation/environments/${id}/`,
    method: 'delete'
  })
}

export const testEnvironmentConnection = (id) => {
  return request({
    url: `/api/automation/environments/${id}/test_connection/`,
    method: 'post'
  })
}

export const testSSHConnection = (data) => {
  return request({
    url: '/api/automation/environments/test_ssh/',
    method: 'post',
    data
  })
}

// 自动化任务相关API
export const getTaskList = (params) => {
  return request({
    url: '/api/automation/tasks/',
    method: 'get',
    params
  })
}

export const createTask = (data) => {
  return request({
    url: '/api/automation/tasks/',
    method: 'post',
    data
  })
}

export const updateTask = (id, data) => {
  return request({
    url: `/api/automation/tasks/${id}/`,
    method: 'put',
    data
  })
}

export const deleteTask = (id) => {
  return request({
    url: `/api/automation/tasks/${id}/`,
    method: 'delete'
  })
}

export const executeTask = (id) => {
  return request({
    url: `/api/automation/tasks/${id}/execute/`,
    method: 'post',
    timeout: 60000  // 执行操作需要更长的超时时间
  })
}

export const stopTask = (id) => {
  return request({
    url: `/api/automation/tasks/${id}/stop/`,
    method: 'post'
  })
}

// 执行历史相关API
export const getExecutionList = (params) => {
  return request({
    url: '/api/automation/executions/',
    method: 'get',
    params
  })
}

export const getExecutionLogs = (id) => {
  return request({
    url: `/api/automation/executions/${id}/logs/`,
    method: 'get'
  })
}

export const getExecutionReports = (id) => {
  return request({
    url: `/api/automation/executions/${id}/reports/`,
    method: 'get'
  })
}

export const deleteExecution = (id) => {
  return request({
    url: `/api/automation/executions/${id}/`,
    method: 'delete'
  })
}

export const bulkDeleteExecutions = (ids) => {
  return request({
    url: '/api/automation/executions/bulk_delete/',
    method: 'delete',
    data: { ids }
  })
}

// 报告相关API
export const getReportList = (params) => {
  return request({
    url: '/api/automation/reports/',
    method: 'get',
    params
  })
}

export const downloadReport = (id) => {
  return request({
    url: `/api/automation/reports/${id}/download/`,
    method: 'get',
    responseType: 'blob',
    timeout: 60000
  })
}

export const previewReport = (id) => {
  return request({
    url: `/api/automation/reports/${id}/preview/`,
    method: 'get'
  })
}

// Webhook配置相关API（CI集成）
export const getWebhookConfigList = (params) => {
  return request({
    url: '/api/automation/webhook-configs/',
    method: 'get',
    params
  })
}

export const createWebhookConfig = (data) => {
  return request({
    url: '/api/automation/webhook-configs/',
    method: 'post',
    data
  })
}

export const updateWebhookConfig = (id, data) => {
  return request({
    url: `/api/automation/webhook-configs/${id}/`,
    method: 'patch',
    data
  })
}

export const deleteWebhookConfig = (id) => {
  return request({
    url: `/api/automation/webhook-configs/${id}/`,
    method: 'delete'
  })
}

// Webhook投递记录相关API
export const getWebhookDeliveryList = (params) => {
  return request({
    url: '/api/automation/webhook-deliveries/',
    method: 'get',
    params
  })
}
