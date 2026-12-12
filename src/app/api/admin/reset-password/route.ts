import { createAdminSupabaseClient } from '@/lib/supabase-admin'
import { createServerSupabaseClient } from '@/lib/supabase-server'
import { NextRequest, NextResponse } from 'next/server'

// Cliente admin con service role — puede cambiar contraseñas de cualquier usuario

export async function POST(req: NextRequest) {
  try {
    // Verificar que quien llama es admin
    const supabase = await createServerSupabaseClient()
    const { data: { user } } = await supabase.auth.getUser()
    if (!user) return NextResponse.json({ error: 'No autenticado' }, { status: 401 })

    const { data: profile } = await supabase
      .from('profiles')
      .select('role')
      .eq('id', user.id)
      .single()

    if (profile?.role !== 'admin') {
      return NextResponse.json({ error: 'Solo administradores pueden cambiar contraseñas de otros usuarios' }, { status: 403 })
    }

    const { userId, password } = await req.json()

    if (!userId || !password) {
      return NextResponse.json({ error: 'userId y password son requeridos' }, { status: 400 })
    }

    if (password.length < 6) {
      return NextResponse.json({ error: 'La contraseña debe tener al menos 6 caracteres' }, { status: 400 })
    }

    const supabaseAdmin = createAdminSupabaseClient()
    const { error } = await supabaseAdmin.auth.admin.updateUserById(userId, { password })

    if (error) return NextResponse.json({ error: error.message }, { status: 500 })

    return NextResponse.json({ ok: true })
  } catch (err: unknown) {
    return NextResponse.json({ error: err instanceof Error ? err.message : "Error interno" }, { status: 500 })
  }
}
