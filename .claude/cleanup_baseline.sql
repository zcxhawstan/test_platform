-- 清理基线E2E测试数据（注意外键顺序：先子后父）
DELETE FROM products_version_test_case
 WHERE test_case_id IN (SELECT id FROM test_cases WHERE case_number LIKE 'TC-BL\_P-%');
DELETE FROM test_cases WHERE case_number LIKE 'TC-BL\_P-%';
DELETE FROM products_test_set
 WHERE version_id IN (SELECT v.id FROM products_version v JOIN products_project pr ON v.project_id=pr.id JOIN products_product p ON pr.product_id=p.id WHERE p.code='BL-P');
DELETE FROM products_version
 WHERE project_id IN (SELECT pr.id FROM products_project pr JOIN products_product p ON pr.product_id=p.id WHERE p.code='BL-P');
DELETE FROM products_project
 WHERE product_id IN (SELECT id FROM products_product WHERE code='BL-P');
DELETE FROM products_product WHERE code='BL-P';
SELECT CONCAT('products:', COUNT(*)) FROM products_product;
SELECT CONCAT('cases:', COUNT(*)) FROM test_cases;
