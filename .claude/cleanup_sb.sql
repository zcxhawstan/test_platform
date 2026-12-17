-- 清理侧边栏E2E数据（按外键子→父顺序）
DELETE FROM products_version_test_case
 WHERE version_id IN (SELECT v.id FROM products_version v JOIN products_project pr ON v.project_id=pr.id JOIN products_product p ON pr.product_id=p.id WHERE p.code='SB-E2E');
DELETE FROM products_test_set
 WHERE version_id IN (SELECT v.id FROM products_version v JOIN products_project pr ON v.project_id=pr.id JOIN products_product p ON pr.product_id=p.id WHERE p.code='SB-E2E');
DELETE FROM products_version
 WHERE project_id IN (SELECT pr.id FROM products_project pr JOIN products_product p ON pr.product_id=p.id WHERE p.code='SB-E2E');
DELETE FROM products_project
 WHERE product_id IN (SELECT id FROM products_product WHERE code='SB-E2E');
DELETE FROM products_product WHERE code='SB-E2E';
DELETE FROM test_cases WHERE case_number LIKE 'TC-SB\_E2E-%' OR title IN ('主库用例B');
SELECT CONCAT('products:', COUNT(*)) FROM products_product;
SELECT CONCAT('cases:', COUNT(*)) FROM test_cases;
