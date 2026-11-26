import { useEffect, useRef } from 'react'
import * as echarts from 'echarts'
import { Box, useTheme } from '@mui/material'

interface Props { option: any; height?: number; onClick?: (p: any) => void }

/** Envoltorio mínimo de Apache ECharts: init, resize y clic para consultar registros. */
export default function Chart({ option, height = 280, onClick }: Props) {
  const el = useRef<HTMLDivElement>(null)
  const inst = useRef<echarts.ECharts>()
  const dark = useTheme().palette.mode === 'dark'
  const opt = useRef(option)
  opt.current = option
  const click = useRef(onClick)
  click.current = onClick

  useEffect(() => {
    const c = echarts.init(el.current!, dark ? 'dark' : undefined)
    inst.current = c
    c.setOption({ backgroundColor: 'transparent', ...opt.current }, true)
    c.on('click', (p) => click.current?.(p))
    const ro = new ResizeObserver(() => c.resize())
    ro.observe(el.current!)
    return () => { ro.disconnect(); c.dispose() }
  }, [dark])
  useEffect(() => { inst.current?.setOption({ backgroundColor: 'transparent', ...option }, true) }, [option])
  return <Box ref={el} sx={{ width: '100%', height, cursor: onClick ? 'pointer' : 'default' }} />
}
