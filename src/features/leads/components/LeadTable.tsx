import { useEffect, useState } from 'react'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Play, Square, Loader2 } from 'lucide-react'

interface Lead {
  domain: string
  source: string
  registration_date: string
  registrar: string
  registrant: string
  has_mx: string
  mx_provider: string
  timestamp: string
}

export function LeadTable() {
  const [leads, setLeads] = useState<Lead[]>([])
  const [loading, setLoading] = useState(true)
  const [isRunning, setIsRunning] = useState(false)
  const [activating, setActivating] = useState(false)

  const checkStatus = async () => {
    try {
      const res = await fetch('/api/status')
      if (res.ok) {
        const data = await res.json()
        setIsRunning(data.is_running)
      }
    } catch (e) {
      console.warn("Backend not reachable")
    }
  }

  const toggleScan = async () => {
    setActivating(true)
    try {
      if (isRunning) {
        await fetch('/api/stop', { method: 'POST' })
        setIsRunning(false)
      } else {
        await fetch('/api/start', { method: 'POST' })
        setIsRunning(true)
      }
    } catch (e) {
      console.error("Failed to toggle scan", e)
    } finally {
      setActivating(false)
    }
  }

  const fetchLeads = async () => {
    try {
      // Try API first, fallback to public CSV if API fails or for legacy
      const res = await fetch('/api/leads')
      if (res.ok) {
        const data = await res.json()
        setLeads(data)
        return
      }

      // Fallback (redundant if API works, but keeps old logic alive)
      const response = await fetch('/leads.csv')
      const text = await response.text()
      const lines = text.split('\n').filter(line => line.trim() !== '')
      const headers = lines[0].split(',')
      const parsedLeads = lines.slice(1).map(line => {
        const values = line.split(',')
        const lead: any = {}
        headers.forEach((header, index) => {
          lead[header.trim()] = values[index]?.trim() || ''
        })
        return lead as Lead
      })
      parsedLeads.sort((a, b) => (parseFloat(b.timestamp) || 0) - (parseFloat(a.timestamp) || 0))
      setLeads(parsedLeads)
    } catch (error) {
      console.error('Failed to fetch leads:', error)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    checkStatus()
    fetchLeads()
    const interval = setInterval(() => {
      fetchLeads()
      checkStatus()
    }, 2000)
    return () => clearInterval(interval)
  }, [])

  return (
    <Card className='w-full'>
      <CardHeader className="flex flex-row items-center justify-between">
        <CardTitle>Detected Leads ({leads.length})</CardTitle>
        <div className="flex items-center gap-2">
          <Button
            variant={isRunning ? "destructive" : "default"}
            size="sm"
            onClick={toggleScan}
            disabled={activating}
          >
            {activating ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> :
              isRunning ? <Square className="mr-2 h-4 w-4Fill" /> :
                <Play className="mr-2 h-4 w-4" />}
            {isRunning ? "Stop Scanning" : "Start Scanning"}
          </Button>
          {isRunning && <Badge variant="outline" className="animate-pulse border-green-500 text-green-500">Live</Badge>}
        </div>
      </CardHeader>
      <CardContent>
        <div className='rounded-md border'>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Domain</TableHead>
                <TableHead>Registration Date</TableHead>
                <TableHead>MX Provider</TableHead>
                <TableHead>Registrant</TableHead>
                <TableHead>Source</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {loading && leads.length === 0 ? (
                <TableRow>
                  <TableCell colSpan={5} className="text-center h-24">Loading leads...</TableCell>
                </TableRow>
              ) : leads.length === 0 ? (
                <TableRow>
                  <TableCell colSpan={5} className="text-center h-24">No leads found yet. Press Start!</TableCell>
                </TableRow>
              ) : (
                leads.map((lead, idx) => (
                  <TableRow key={idx}>
                    <TableCell className="font-medium">{lead.domain}</TableCell>
                    <TableCell>{lead.registration_date}</TableCell>
                    <TableCell>
                      <Badge variant={lead.mx_provider && (lead.mx_provider.includes('Google') || lead.mx_provider.includes('Microsoft')) ? 'default' : 'secondary'}>
                        {lead.mx_provider}
                      </Badge>
                    </TableCell>
                    <TableCell>{lead.registrant}</TableCell>
                    <TableCell className="text-muted-foreground text-xs">{lead.source}</TableCell>
                  </TableRow>
                ))
              )}
            </TableBody>
          </Table>
        </div>
      </CardContent>
    </Card>
  )
}
