import {useOutletContext} from 'react-router-dom'
import './badge.css'

export function useCounts() {
  return useOutletContext() || {}
}

export default function Badge({count}) {
  return count > 0 ? <sup className="entry-count" aria-label={count+'条'}>{count>99?'99+':count}</sup> : null
}
