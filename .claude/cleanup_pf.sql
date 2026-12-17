DELETE FROM test_plan_cases
 WHERE test_plan_id IN (SELECT id FROM test_plans WHERE name LIKE '筛选\_%');
DELETE FROM test_plans WHERE name LIKE '筛选\_%';
SELECT CONCAT('plans:', COUNT(*)) FROM test_plans;
