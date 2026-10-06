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

// ------- 子用例集（基线管理） -------
export const getVersionTestSets = (versionId) => {
  return request({ url: `/api/products/versions/${versionId}/test_sets/`, method: 'get' })
}

export const getSetCases = (setId) => {
  return request({ url: `/api/products/test-sets/${setId}/cases/`, method: 'get' })
}

export const createTestSet = (data) => {
  return request({ url: '/api/products/test-sets/', method: 'post', data })
}

export const deleteTestSet = (id) => {
  return request({ url: `/api/products/test-sets/${id}/`, method: 'delete' })
}

export const addCasesToSet = (setId, caseIds) => {
  return request({
    url: `/api/products/test-sets/${setId}/add_cases/`,
    method: 'post', data: { case_ids: caseIds }
  })
}

export const removeSetCase = (setId, relationId) => {
  return request({
    url: `/api/products/test-sets/${setId}/remove_case/`,
    method: 'post', data: { relation_id: relationId }
  })
}

export const createCaseInVersion = (versionId, data) => {
  return request({
    url: `/api/products/versions/${versionId}/create_case_in_version/`,
    method: 'post', data
  })
}

export const createCaseInSet = (setId, data) => {
  return request({
    url: `/api/products/test-sets/${setId}/create_case/`,
    method: 'post', data
  })
}

export const syncSetsToBaselineApi = (versionId) => {
  return request({
    url: `/api/products/versions/${versionId}/sync_sets_to_baseline/`,
    method: 'post', data: {}
  })
}

// 从其他版本基线批量引入用例（版本间同步）
export const bindVersionCasesFromVersions = (versionId, fromVersionId) => {
  return request({
    url: `/api/products/versions/${versionId}/bind_version_cases_from_versions/`,
    method: 'post', data: { from_version_id: fromVersionId }
  })
}
