import {
  Button,
  Card,
  Col,
  Empty,
  Form,
  Input,
  InputNumber,
  Row,
  Slider,
  Space,
  Tabs,
  Tag,
  Typography,
  message,
} from 'antd'
import { useCallback, useEffect, useState } from 'react'
import { api, unwrap, type ApiResp } from '../../api/client'
import { ImageUpload } from '../../components/ImageUpload'

const { Title, Text } = Typography

type Hit = {
  image_id: string
  image_url: string
  title?: string
  category?: string
  tags?: string[]
  score?: number
}

export default function SearchPage() {
  const [tab, setTab] = useState('text')
  const [loading, setLoading] = useState(false)
  const [hits, setHits] = useState<Hit[]>([])
  const [textQuery, setTextQuery] = useState('一只柯基')
  const [textTopK, setTextTopK] = useState(20)
  const [imgFiles, setImgFiles] = useState<File[]>([])
  const [imgUrl, setImgUrl] = useState('')
  const [hybridQuery, setHybridQuery] = useState('')
  const [hybridImgUrl, setHybridImgUrl] = useState('')
  const [wImg, setWImg] = useState(0.5)
  const [wT2I, setWT2I] = useState(0.3)
  const [wT2T, setWT2T] = useState(0.2)
  const [topK, setTopK] = useState(20)

  const runText = async () => {
    setLoading(true)
    try {
      const { data } = await api.post<ApiResp<Hit[]>>('/api/search/text', {
        query: textQuery,
        top_k: textTopK,
        filter: '',
      })
      setHits(unwrap(data))
    } catch (e: unknown) {
      message.error(e instanceof Error ? e.message : String(e))
    } finally {
      setLoading(false)
    }
  }

  const runImage = async () => {
    setLoading(true)
    try {
      const fd = new FormData()
      if (imgFiles[0]) {
        fd.append('file', imgFiles[0])
      } else if (imgUrl) {
        fd.append('image_url', imgUrl)
      } else {
        message.warning('请上传图片或填写图片 URL')
        setLoading(false)
        return
      }
      fd.append('top_k', String(topK))
      const { data } = await api.post<ApiResp<Hit[]>>('/api/search/image', fd, {
        headers: { 'Content-Type': 'multipart/form-data' },
      })
      setHits(unwrap(data))
    } catch (e: unknown) {
      message.error(e instanceof Error ? e.message : String(e))
    } finally {
      setLoading(false)
    }
  }

  const runHybrid = async () => {
    setLoading(true)
    try {
      const body: Record<string, unknown> = {
        query: hybridQuery || null,
        image_url: hybridImgUrl || null,
        weight_img: wImg,
        weight_text_to_img: wT2I,
        weight_text_to_text: wT2T,
        top_k: topK,
        filter: '',
      }
      const { data } = await api.post<ApiResp<Hit[]>>('/api/search/hybrid', body)
      setHits(unwrap(data))
    } catch (e: unknown) {
      message.error(e instanceof Error ? e.message : String(e))
    } finally {
      setLoading(false)
    }
  }

  const onKey = useCallback(
    (e: KeyboardEvent) => {
      if (e.key === '/' && tab === 'text') {
        e.preventDefault()
        const el = document.getElementById('search-text-input')
        el?.focus()
      }
      if (e.key === 'Escape') {
        ;(document.activeElement as HTMLElement | null)?.blur?.()
      }
    },
    [tab],
  )

  useEffect(() => {
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onKey])

  return (
    <div>
      <Title level={3}>搜索</Title>
      <Text type="secondary">以文搜图 / 以图搜图 / 图文混合（按 / 聚焦文本框）</Text>
      <Tabs
        style={{ marginTop: 16 }}
        activeKey={tab}
        onChange={setTab}
        items={[
          {
            key: 'text',
            label: '以文搜图',
            children: (
              <Space direction="vertical" style={{ width: '100%' }} size="large">
                <Form layout="inline">
                  <Form.Item label="Query">
                    <Input
                      id="search-text-input"
                      value={textQuery}
                      onChange={(e) => setTextQuery(e.target.value)}
                      style={{ width: 360 }}
                      placeholder="描述你想找的图片"
                    />
                  </Form.Item>
                  <Form.Item label="Top K">
                    <InputNumber min={1} max={200} value={textTopK} onChange={(v) => setTextTopK(Number(v) || 20)} />
                  </Form.Item>
                  <Button type="primary" onClick={runText} loading={loading}>
                    搜索
                  </Button>
                </Form>
              </Space>
            ),
          },
          {
            key: 'image',
            label: '以图搜图',
            children: (
              <Space direction="vertical" style={{ width: '100%' }} size="large">
                <ImageUpload fileList={imgFiles} onChange={setImgFiles} />
                <Input
                  placeholder="或填写公网图片 URL"
                  value={imgUrl}
                  onChange={(e) => setImgUrl(e.target.value)}
                  style={{ maxWidth: 560 }}
                />
                <Space>
                  <Text>Top K</Text>
                  <InputNumber min={1} max={200} value={topK} onChange={(v) => setTopK(Number(v) || 20)} />
                  <Button type="primary" onClick={runImage} loading={loading}>
                    搜索
                  </Button>
                </Space>
              </Space>
            ),
          },
          {
            key: 'hybrid',
            label: '图文混合',
            children: (
              <Space direction="vertical" style={{ width: '100%' }} size="large">
                <Input.TextArea
                  rows={2}
                  placeholder="文本 query（可选）"
                  value={hybridQuery}
                  onChange={(e) => setHybridQuery(e.target.value)}
                />
                <Input
                  placeholder="图片 URL（与文本一起参与混合检索）"
                  value={hybridImgUrl}
                  onChange={(e) => setHybridImgUrl(e.target.value)}
                />
                <Row gutter={16} style={{ maxWidth: 720 }}>
                  <Col span={8}>
                    <Text>图片路权重</Text>
                    <Slider min={0} max={1} step={0.05} value={wImg} onChange={(v) => setWImg(v as number)} />
                  </Col>
                  <Col span={8}>
                    <Text>文→图</Text>
                    <Slider min={0} max={1} step={0.05} value={wT2I} onChange={(v) => setWT2I(v as number)} />
                  </Col>
                  <Col span={8}>
                    <Text>文→文向量</Text>
                    <Slider min={0} max={1} step={0.05} value={wT2T} onChange={(v) => setWT2T(v as number)} />
                  </Col>
                </Row>
                <Space>
                  <Text>Top K</Text>
                  <InputNumber min={1} max={200} value={topK} onChange={(v) => setTopK(Number(v) || 20)} />
                  <Button type="primary" onClick={runHybrid} loading={loading}>
                    搜索
                  </Button>
                </Space>
              </Space>
            ),
          },
        ]}
      />

      <Title level={5} style={{ marginTop: 24 }}>
        结果
      </Title>
      {!hits.length ? (
        <Empty description="暂无结果，先上传图片到图库或调整 query" />
      ) : (
        <Row gutter={[16, 16]}>
          {hits.map((h) => (
            <Col xs={24} sm={12} md={8} lg={6} key={h.image_id}>
              <Card
                hoverable
                cover={
                  h.image_url ? (
                    <img alt={h.title} src={h.image_url} style={{ height: 180, objectFit: 'cover' }} />
                  ) : null
                }
              >
                <Card.Meta
                  title={h.title || h.image_id}
                  description={
                    <Space direction="vertical" size={4}>
                      <Text type="secondary">相似度 {((h.score ?? 0) * 100).toFixed(1)}%</Text>
                      <div>
                        {h.category ? <Tag>{h.category}</Tag> : null}
                        {(h.tags || []).slice(0, 4).map((t) => (
                          <Tag key={t}>{t}</Tag>
                        ))}
                      </div>
                    </Space>
                  }
                />
              </Card>
            </Col>
          ))}
        </Row>
      )}
    </div>
  )
}
