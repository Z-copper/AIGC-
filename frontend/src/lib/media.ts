/**
 * 真图判定。
 *
 * 只有 http(s) 绝对地址，或控制面直出的 /artifacts/ 相对地址，才算真图。
 * provider 的 mock:// 是占位协议，塞进 <img> 会变成破图标——那比空着更容易让人
 * 误判「已经出过图了」，所以一律当没有处理。
 */
export function isRealImage(src?: string): boolean {
  if (!src) return false
  return /^https?:/i.test(src) || src.startsWith('/artifacts/')
}
