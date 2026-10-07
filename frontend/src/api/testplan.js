import request from '@/utils/request'

export const getTestPlanList = (params) => {
  return request({
    url: '/api/testplans/',
    method: 'get',
    params
  })
}

export const createTestPlan = (data) => {
  return request({
    url: '/api/testplans/',
    method: 'post',
    data
  })
}

export const updateTestPlan = (id, data) => {
  return request({
    url: `/api/testplans/${id}/`,
    method: 'patch',
    data
  })
}

export const deleteTestPlan = (id) => {
  return request({
    url: `/api/testplans/${id}/`,
    method: 'delete'
  })
}

export const getTestPlanDetail = (id) => {
  return request({
    url: `/api/testplans/${id}/`,
    method: 'get'
  })
}

export const removeCaseFromPlan = (planId, caseId) => {
  return request({
    url: `/api/testplans/${planId}/remove_case/${caseId}/`,
    method: 'delete'
  })
}

export const executeCase = (planId, caseId, data) => {
  return request({
    url: `/api/testplans/${planId}/cases/${caseId}/execute/`,
    method: 'post',
    data
  })
}

export const getTestPlanStatistics = () => {
  return request({
    url: '/api/testplans/overview/',
    method: 'get'
  })
}

// 计划编排：添加用例（手动/自动化 + 绑定自动化任务）
export const addCasesToPlan = (planId, data) => {
  return request({
    url: `/api/testplans/${planId}/add_cases/`,
    method: 'post', data
  })
}

// 执行计划（自动化项触发，手动项待人工记录）
export const executePlan = (planId) => {
  return request({
    url: `/api/testplans/${planId}/execute/`,
    method: 'post', data: {}
  })
}

// 同步自动化执行结果（前端轮询）
export const syncPlanResults = (planId) => {
  return request({
    url: `/api/testplans/${planId}/sync_results/`,
    method: 'post', data: {}
  })
}

// 单计划统计（手动+自动化聚合）
export const getPlanStatistics = (planId) => {
  return request({
    url: `/api/testplans/${planId}/statistics/`,
    method: 'get'
  })
}

// 计划测试报告
export const getPlanReport = (planId) => {
  return request({
    url: `/api/testplans/${planId}/report/`,
    method: 'get'
  })
}
