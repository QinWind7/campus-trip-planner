import type { CityItem } from '../types/plan'

/** 与后端 backend/app/core/config.py 的 CITY_LIST 保持一致（离线可用；运行时也可通过 /api/v1/cities 校验） */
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

export function isSupportedCity(name: string): boolean {
  return CITY_OPTIONS.some((city) => city.name === name)
}

export function normalizeCity(name: string | undefined | null): string {
  const trimmed = (name ?? '').trim()
  return isSupportedCity(trimmed) ? trimmed : DEFAULT_CITY
}
