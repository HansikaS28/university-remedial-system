import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { validatePasswordStrength } from '../src/utils/passwordValidation.ts';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const srcRoot = path.resolve(__dirname, '../src');

test('validatePasswordStrength enforces security rules cleanly', () => {
  assert.ok(validatePasswordStrength('short1') !== null);
  assert.ok(validatePasswordStrength('OnlyLettersPass') !== null);
  assert.ok(validatePasswordStrength('1234567890') !== null);
  assert.ok(validatePasswordStrength(' ValidPass123 ') !== null);
  assert.ok(validatePasswordStrength('ValidPass123', 'Mismatch123') !== null);
  assert.equal(validatePasswordStrength('ValidPass123', 'ValidPass123'), null);
});

test('App.tsx wires all Admin University-Wide and Auth routes', () => {
  const appSource = fs.readFileSync(path.join(srcRoot, 'App.tsx'), 'utf-8');
  const requiredRoutes = [
    '/login/student',
    '/login/teacher',
    '/register/student',
    '/register/teacher',
    '/forgot-password',
    '/reset-password',
    '/change-password',
    '/admin/teacher-approvals',
    '/admin/teachers',
    '/admin/teachers/:teacherId',
    '/admin/remedial-list',
    '/admin/timetable',
  ];
  for (const route of requiredRoutes) {
    assert.ok(appSource.includes(route), `Missing route in App.tsx: ${route}`);
  }
});

test('Sidebar.tsx includes Admin Monitoring, Consolidated List, and Centralized Timetable links', () => {
  const sidebarSource = fs.readFileSync(path.join(srcRoot, 'components/Sidebar.tsx'), 'utf-8');
  for (const navPath of [
    '/admin/teacher-approvals',
    '/admin/teachers',
    '/admin/remedial-list',
    '/admin/timetable',
  ]) {
    assert.ok(sidebarSource.includes(navPath), `Missing Admin nav link in Sidebar.tsx: ${navPath}`);
  }
});
