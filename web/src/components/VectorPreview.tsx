import { Button, Typography } from 'antd'
import { useState } from 'react'

const { Text } = Typography

type Props = {
  vec: number[]
  norm: number
  fullDim?: number
}

export function VectorPreview({ vec, norm, fullDim = 3072 }: Props) {
  const [expanded, setExpanded] = useState(false)
  const preview = vec.map((v) => v.toFixed(4)).join(', ')
  return (
    <div style={{ fontFamily: 'monospace', fontSize: 12 }}>
      <div>
        <Text type="secondary">norm: </Text>
        {norm.toFixed(4)}
      </div>
      <div style={{ wordBreak: 'break-all' }}>
        [{preview}
        {!expanded ? ', ...' : ''}]
      </div>
      <Button size="small" type="link" onClick={() => setExpanded(!expanded)}>
        {expanded ? '折叠' : `查看完整 ${fullDim} 维`}
      </Button>
    </div>
  )
}
