// Dataset provenance stays in the original tags for administration and statistics.
// The six fictional campus storylines use a reader-facing content label.
export function visiblePostTags(tags) {
  if (typeof tags !== 'string') return ''
  const tokens = tags.trim().split(/\s+/)
  if (!tokens.includes('#模拟演示') || !tokens.includes('#校园故事')) return tags
  return tokens.filter(tag => tag !== '#模拟演示')
    .map(tag => tag === '#校园故事' ? '#校园故事（角色创作）' : tag)
    .join(' ')
}
