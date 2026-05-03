import { Button, Card, Modal, Space, Table, Tabs, Tag, Typography, message } from 'antd'
import type { ColumnsType } from 'antd/es/table'
import { useCallback, useEffect, useState } from 'react'
import { api, unwrap, type ApiResp } from '../../api/client'
import { ScatterChart, type ScatterPoint } from '../../components/ScatterChart'
import { VectorPreview } from '../../components/VectorPreview'

const { Title, Text } = Typography

type EntityRow = {
  image_id: string
  image_url: string
  title?: string
  category?: string
  tags?: string[]
  created_at?: number
  image_vector_preview: number[]
  image_vector_norm: number
  text_vector_preview: number[]
  text_vector_norm: number
}

export default function AdminPage() {
  const [overview, setOverview] = useState<unknown>(null)
  const [entities, setEntities] = useState<EntityRow[]>([])
  const [page, setPage] = useState(1)
  const [scatter, setScatter] = useState<ScatterPoint[]>([])
  const [scatterLoading, setScatterLoading] = useState(false)
  const [fullVec, setFullVec] = useState<{ field: string; vec: number[] } | null>(null)

  const loadOverview = useCallback(async () => {
    try {
      const { data } = await api.get<ApiResp<unknown>>('/api/admin/collection')
      setOverview(unwrap(data))
    } catch (e: unknown) {
      message.error(e instanceof Error ? e.message : String(e))
    }
  }, [])

  const loadEntities = useCallback(async () => {
    try {
      const { data } = await api.get<ApiResp<{ items: EntityRow[] }>>('/api/admin/entities', {
        params: { page, size: 20 },
      })
      setEntities(unwrap(data).items)
    } catch (e: unknown) {
      message.error(e instanceof Error ? e.message : String(e))
    }
  }, [page])

  useEffect(() => {
    void loadOverview()
  }, [loadOverview])

  useEffect(() => {
    void loadEntities()
  }, [loadEntities])

  const runVisualize = async () => {
    setScatterLoading(true)
    try {
      const { data } = await api.post<ApiResp<ScatterPoint[]>>('/api/admin/visualize', { sample_size: 500 })
      setScatter(unwrap(data))
    } catch (e: unknown) {
      message.error(e instanceof Error ? e.message : String(e))
    } finally {
      setScatterLoading(false)
    }
  }

  const fetchFullVector = async (imageId: string, field: 'image_vector' | 'text_vector') => {
    try {
      const { data } = await api.get<ApiResp<{ vector: number[] }>>(`/api/admin/entities/${imageId}/vector`, {
        params: { field },
      })
      const body = unwrap(data)
      setFullVec({ field, vec: body.vector })
    } catch (e: unknown) {
      message.error(e instanceof Error ? e.message : String(e))
    }
  }

  const overviewTab = (
    <Card>
      {!overview ? (
        <Text>加载中…</Text>
      ) : (
        <pre style={{ maxHeight: 480, overflow: 'auto', fontSize: 12 }}>
          {JSON.stringify(overview, null, 2)}
        </pre>
      )}
      <Button onClick={() => void loadOverview()} style={{ marginTop: 8 }}>
        刷新
      </Button>
    </Card>
  )

  const cols: ColumnsType<EntityRow> = [
    {
      title: 'image_id',
      dataIndex: 'image_id',
      width: 200,
      render: (id: string) => (
        <Space>
          <Text copyable>{id}</Text>
        </Space>
      ),
    },
    {
      title: '缩略图',
      dataIndex: 'image_url',
      width: 88,
      render: (u: string) => (u ? <img src={u} alt="" style={{ width: 64, height: 64, objectFit: 'cover' }} /> : null),
    },
    { title: 'title', dataIndex: 'title', ellipsis: true },
    { title: 'category', dataIndex: 'category', width: 100 },
    {
      title: 'tags',
      dataIndex: 'tags',
      render: (tags: string[]) => (tags || []).map((t) => <Tag key={t}>{t}</Tag>),
    },
    {
      title: 'image_vector',
      key: 'iv',
      width: 220,
      render: (_, r) => (
        <VectorPreview vec={r.image_vector_preview} norm={r.image_vector_norm} />
      ),
    },
    {
      title: 'text_vector',
      key: 'tv',
      width: 220,
      render: (_, r) => (
        <VectorPreview vec={r.text_vector_preview} norm={r.text_vector_norm} />
      ),
    },
    {
      title: '操作',
      key: 'op',
      width: 200,
      render: (_, r) => (
        <Space direction="vertical" size={4}>
          <Button size="small" onClick={() => void fetchFullVector(r.image_id, 'image_vector')}>
            完整 image 向量
          </Button>
          <Button size="small" onClick={() => void fetchFullVector(r.image_id, 'text_vector')}>
            完整 text 向量
          </Button>
        </Space>
      ),
    },
  ]

  const indexTab = (
    <Space direction="vertical" style={{ width: '100%' }}>
      <Text>索引维护（重建会短暂影响检索）</Text>
      <Space wrap>
        <Button onClick={async () => {
          try {
            await api.post('/api/admin/collection/load')
            message.success('已 load')
          } catch (e: unknown) {
            message.error(e instanceof Error ? e.message : String(e))
          }
        }}
        >
          Load collection
        </Button>
        <Button onClick={async () => {
          try {
            await api.post('/api/admin/collection/release')
            message.success('已 release')
          } catch (e: unknown) {
            message.error(e instanceof Error ? e.message : String(e))
          }
        }}
        >
          Release collection
        </Button>
        <Button
          danger
          onClick={() => {
            Modal.confirm({
              title: '确认重建向量索引？',
              onOk: async () => {
                try {
                  await api.post('/api/admin/index/rebuild', {})
                  message.success('已提交重建')
                  void loadOverview()
                } catch (e: unknown) {
                  message.error(e instanceof Error ? e.message : String(e))
                }
              },
            })
          }}
        >
          重建索引
        </Button>
      </Space>
    </Space>
  )

  return (
    <div>
      <Title level={3}>向量数据管理</Title>
      <Tabs
        items={[
          { key: '1', label: 'Collection 概览', children: overviewTab },
          {
            key: '2',
            label: 'Entity 浏览',
            children: (
              <Table
                rowKey="image_id"
                columns={cols}
                dataSource={entities}
                pagination={{ current: page, pageSize: 20, onChange: setPage }}
                scroll={{ x: 1200 }}
              />
            ),
          },
          {
            key: '3',
            label: '向量可视化',
            children: (
              <Space direction="vertical" style={{ width: '100%' }}>
                <Button type="primary" loading={scatterLoading} onClick={() => void runVisualize()}>
                  抽样并降维 (UMAP)
                </Button>
                {scatter.length ? (
                  <ScatterChart points={scatter} />
                ) : (
                  <Text type="secondary">点击按钮生成散点图（需库中有足够向量）</Text>
                )}
              </Space>
            ),
          },
          { key: '4', label: 'Index 信息', children: indexTab },
        ]}
      />

      <Modal
        title={fullVec ? `完整向量 (${fullVec.field})` : '向量'}
        open={!!fullVec}
        width={800}
        onCancel={() => setFullVec(null)}
        footer={null}
      >
        {fullVec ? (
          <div style={{ maxHeight: 560, overflow: 'auto', fontFamily: 'monospace', fontSize: 11 }}>
            {JSON.stringify(fullVec.vec)}
          </div>
        ) : null}
      </Modal>
    </div>
  )
}
