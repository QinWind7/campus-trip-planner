import type { CityItem, QuickPreset } from '../types/plan'

/** 与后端 backend/app/core/config.py 的 CITY_LIST 保持一致（离线可用） */
export const CITY_OPTIONS: CityItem[] = [
  { slug: 'hefei', name: '合肥', source_doc: 'hefei.md' },
  { slug: 'nanjing', name: '南京', source_doc: 'nanjing.md' },
  { slug: 'wuhan', name: '武汉', source_doc: 'wuhan.md' },
  { slug: 'hangzhou', name: '杭州', source_doc: 'hangzhou.md' },
  { slug: 'suzhou', name: '苏州', source_doc: 'suzhou.md' },
  { slug: 'zhengzhou', name: '郑州', source_doc: 'zhengzhou.md' },
  { slug: 'xuzhou', name: '徐州', source_doc: 'xuzhou.md' },
  { slug: 'luoyang', name: '洛阳', source_doc: 'luoyang.md' },
]

export const DEFAULT_CITY = '合肥'

/** 快捷按钮：一键生成常见学生穷游方案 */
export const QUICK_PRESETS: QuickPreset[] = [
  { label: '合肥2天学生穷游', city: '合肥', days: 2, budget: 500, preference: '学生穷游' },
  { label: '南京3天学生穷游', city: '南京', days: 3, budget: 800, preference: '学生穷游' },
]

export const HEFEI_QUICK_PRESET: QuickPreset = QUICK_PRESETS[0]

export function isSupportedCity(name: string): boolean {
  return CITY_OPTIONS.some((city) => city.name === name)
}

export function normalizeCity(name: string | undefined | null): string {
  const trimmed = (name ?? '').trim()
  return isSupportedCity(trimmed) ? trimmed : DEFAULT_CITY
}
