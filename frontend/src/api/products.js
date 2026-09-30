import request from '@/utils/request'

// 产品
export const getProductList = (params) => {
  return request({ url: '/api/products/', method: 'get', params })
}

export const getProductTree = () => {
  return request({ url: '/api/products/tree/', method: 'get' })
}

export const createProduct = (data) => {
  return request({ url: '/api/products/', method: 'post', data })
}

export const updateProduct = (id, data) => {
  return request({ url: `/api/products/${id}/`, method: 'patch', data })
}

export const deleteProduct = (id) => {
  return request({ url: `/api/products/${id}/`, method: 'delete' })
}

// 子项目
export const getProjectList = (params) => {
  return request({ url: '/api/products/projects/', method: 'get', params })
}

export const createProject = (data) => {
  return request({ url: '/api/products/projects/', method: 'post', data })
}

export const updateProject = (id, data) => {
  return request({ url: `/api/products/projects/${id}/`, method: 'patch', data })
}

export const deleteProject = (id) => {
  return request({ url: `/api/products/projects/${id}/`, method: 'delete' })
}

// 子版本
export const getVersionList = (params) => {
  return request({ url: '/api/products/versions/', method: 'get', params })
}

export const createVersion = (data) => {
  return request({ url: '/api/products/versions/', method: 'post', data })
}

export const updateVersion = (id, data) => {
  return request({ url: `/api/products/versions/${id}/`, method: 'patch', data })
}

export const deleteVersion = (id) => {
  return request({ url: `/api/products/versions/${id}/`, method: 'delete' })
}

// 版本-用例关联
export const getVersionCases = (versionId) => {
  return request({ url: `/api/products/versions/${versionId}/cases/`, method: 'get' })
}

export const bindVersionCases = (versionId, caseIds) => {
  return request({
    url: `/api/products/versions/${versionId}/bind_cases/`,
    method: 'post', data: { case_ids: caseIds }
  })
}

export const unbindVersionCase = (versionId, relationId) => {
  return request({
    url: `/api/products/versions/${versionId}/unbind_case/`,
    method: 'post', data: { relation_id: relationId }
  })
}

export const updateVersionCaseStatus = (versionId, relationId, executionStatus) => {
  return request({
    url: `/api/products/versions/${versionId}/update_case_status/`,
    method: 'post', data: { relation_id: relationId, execution_status: executionStatus }
  })
}

export const getVersionCaseStatistics = (versionId) => {
  return request({ url: `/api/products/versions/${versionId}/case_statistics/`, method: 'get' })
}

// 用例列表（绑定用例时选择用）
export const getTestCaseOptions = (params) => {
  return request({ url: '/api/testcases/', method: 'get', params })
}
