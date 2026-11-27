import { useMemo, useState } from 'react'
import { UserContext } from './user-context'

export function UserProvider({ children }) {
  const [userId, setUserId] = useState(() => localStorage.getItem('researchgraph_user_id') || '')

  const updateUserId = (value) => {
    const normalized = value.trim()
    setUserId(normalized)
    if (normalized) localStorage.setItem('researchgraph_user_id', normalized)
    else localStorage.removeItem('researchgraph_user_id')
  }

  const value = useMemo(() => ({ userId, setUserId: updateUserId }), [userId])
  return <UserContext.Provider value={value}>{children}</UserContext.Provider>
}
