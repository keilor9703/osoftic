import { useEffect, useRef } from 'react'
import * as echarts from 'echarts'
import { Box } from '@mui/material'

interface Props { option: any; height?: number; onClick?: (p: any) => void }

/** Envoltorio mínimo de Apache ECharts: init, resize y clic para consultar registros. */
export default function Chart({ option, height = 280, onClick }: Props) {
  const el = useRef<HTMLDivElement>(null)
  const inst = useRef<echarts.ECharts>()
  const click = useRef(onClick)
  click.current = onClick

  useEffect(() => {
    const c = echarts.init(el.current!)
    inst.current = c
    c.on('click', (p) => click.current?.(p))
    const ro = new ResizeObserver(() => c.resize())
    ro.observe(el.current!)
    return () => { ro.disconnect(); c.dispose() }
  }, [])
  useEffect(() => { inst.current?.setOption(option, true) }, [option])
  return <Box ref={el} sx={{ width: '100%', height, cursor: onClick ? 'pointer' : 'default' }} />
}
